"""Durable storage: SQLite in WAL mode with synchronous=FULL.

One writer thread owns the database. Requests are queued and answered through
concurrent.futures.Future objects, so both the threaded and the asyncio server
can use it.  Flush policies:
  per_save : one transaction (one fsync) per request
  group    : take everything waiting in the queue (up to batch_max), run it in
             one transaction, one fsync, then answer all of them (group commit)
An ACK is only sent after the future completes, i.e. after COMMIT returned.
"""
import queue
import sqlite3
import threading
import time
from concurrent.futures import Future

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, student TEXT, created REAL);
CREATE TABLE IF NOT EXISTS saves(student TEXT, seq INTEGER, qid INTEGER, answer TEXT, ts REAL,
                                 PRIMARY KEY(student, seq));
CREATE TABLE IF NOT EXISTS answers(student TEXT, qid INTEGER, seq INTEGER, answer TEXT,
                                   PRIMARY KEY(student, qid));
CREATE TABLE IF NOT EXISTS submissions(student TEXT PRIMARY KEY, seq INTEGER, ts REAL);
"""


class Store:
    def __init__(self, path, mode="group", batch_max=512):
        self.path = path
        self.mode = mode
        self.batch_max = 1 if mode == "per_save" else batch_max
        self.q = queue.Queue()
        self.commits = 0
        self.ops_done = 0
        self.commit_time = 0.0
        self.batch_sizes = []
        self._ready = threading.Event()
        self.t = threading.Thread(target=self._writer, daemon=True, name="store-writer")
        self.t.start()
        self._ready.wait()

    # ---- public API: every call returns a Future ----
    def call(self, op, *args) -> Future:
        f = Future()
        self.q.put((op, args, f))
        return f

    def qsize(self):
        return self.q.qsize()

    # ---- operations (run inside the writer thread) ----
    def _op_login(self, c, student, token):
        c.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?)", (token, student, time.time()))
        return True

    def _op_lookup(self, c, token):
        r = c.execute("SELECT student FROM sessions WHERE token=?", (token,)).fetchone()
        return r[0] if r else None

    def _op_save(self, c, student, seq, qid, answer):
        if c.execute("SELECT 1 FROM submissions WHERE student=?", (student,)).fetchone():
            return "SUBMITTED"
        cur = c.execute("INSERT OR IGNORE INTO saves VALUES(?,?,?,?,?)",
                        (student, seq, qid, answer, time.time()))
        if cur.rowcount == 0:
            return "DUPLICATE"          # retry of a save we already hold: ACK again, no change
        c.execute("""INSERT INTO answers VALUES(?,?,?,?)
                     ON CONFLICT(student,qid) DO UPDATE SET seq=excluded.seq, answer=excluded.answer
                     WHERE excluded.seq > answers.seq""", (student, qid, seq, answer))
        return "OK"

    def _op_submit(self, c, student, seq):
        cur = c.execute("INSERT OR IGNORE INTO submissions VALUES(?,?,?)", (student, seq, time.time()))
        return "OK" if cur.rowcount == 1 else "DUPLICATE"

    def _op_held(self, c, student):
        rows = c.execute("SELECT seq FROM saves WHERE student=? ORDER BY seq", (student,)).fetchall()
        sub = c.execute("SELECT 1 FROM submissions WHERE student=?", (student,)).fetchone()
        return {"seqs": [r[0] for r in rows], "submitted": bool(sub)}

    def _writer(self):
        c = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=FULL")
        c.executescript(SCHEMA)
        self._ready.set()
        while True:
            batch = [self.q.get()]
            while len(batch) < self.batch_max:
                try:
                    batch.append(self.q.get_nowait())
                except queue.Empty:
                    break
            t0 = time.perf_counter()
            results = []
            c.execute("BEGIN")
            for op, args, f in batch:
                try:
                    results.append((f, getattr(self, "_op_" + op)(c, *args), None))
                except Exception as e:  # noqa: BLE001
                    results.append((f, None, e))
            c.execute("COMMIT")          # fsync happens here (synchronous=FULL)
            self.commit_time += time.perf_counter() - t0
            self.commits += 1
            self.ops_done += len(batch)
            self.batch_sizes.append(len(batch))
            for f, r, e in results:      # ACKs are released only after the commit
                if e:
                    f.set_exception(e)
                else:
                    f.set_result(r)
