"""Session tokens, resume, idempotency and the request logic shared by all servers.

ExamCore.handle(state, msg) returns either
    ("now", response_dict)                      -> send immediately
    ("wait", future, finish_fn)                 -> wait for the durable write, then send finish_fn(result)
so the threaded server can block on the future and the asyncio server can await it.
"""
import secrets
import time

PAPER_QUESTIONS = 40
QUESTION_TEXT = ("Explain the role of the TCP accept queue and what happens when it is full. " * 12)[:900]


class ConnState:
    __slots__ = ("ip", "token", "student", "opened")

    def __init__(self, ip):
        self.ip = ip
        self.token = None
        self.student = None
        self.opened = time.monotonic()


class ExamCore:
    def __init__(self, store, limits, metrics, exam_seconds=3600, submit_grace=5.0):
        self.store = store
        self.limits = limits
        self.m = metrics
        self.exam_end = time.time() + exam_seconds
        self.submit_grace = submit_grace
        self.tokens = {}   # in-memory cache: token -> student (DB is the source of truth)
        self.paper = {"questions": [{"qid": i, "text": QUESTION_TEXT} for i in range(1, PAPER_QUESTIONS + 1)]}

    def remaining_ms(self):
        return max(0, int((self.exam_end - time.time()) * 1000))

    def ack(self, seq=None, **extra):
        return {"op": "ACK", "seq": seq, "remaining_ms": self.remaining_ms(), **extra}

    def err(self, reason, seq=None, op="ERR", **extra):
        return {"op": op, "seq": seq, "reason": reason, "remaining_ms": self.remaining_ms(), **extra}

    def handle(self, st: ConnState, msg: dict):
        op = msg.get("op")
        seq = msg.get("seq")
        if op == "LOGIN":
            if st.token is not None:
                return ("now", self.err("already logged in on this connection", seq))
            student = str(msg.get("student", ""))
            if not student:
                return ("now", self.err("missing student id", seq))
            if not self.limits.login_allowed(st.ip):
                self.m.inc("login_rate_limited")
                return ("now", self.err("login rate limit, retry later", seq, op="BUSY", retry_after_ms=1000))
            token = secrets.token_hex(16)

            def finish(_):
                reason = self.limits.on_login(st.ip, token)
                if reason:
                    return self.err(reason, seq)
                st.token, st.student = token, student
                self.tokens[token] = student
                self.m.inc("logins")
                return self.ack(seq, token=token)
            return ("wait", self.store.call("login", student, token), finish)

        if op == "RESUME":
            token = str(msg.get("token", ""))
            if st.token is not None:
                return ("now", self.err("already logged in on this connection", seq))
            student = self.tokens.get(token)
            if student is None:
                # Not cached (e.g. server restarted): look it up in the DB first,
                # then the server calls after_lookup().
                return ("lookup", self.store.call("lookup", token), token, seq)
            return self._resume_ok(st, token, student, seq)

        if st.token is None:
            return ("now", self.err("not logged in", seq))

        if op == "HEARTBEAT":
            self.m.inc("heartbeats")
            return ("now", self.ack(seq))

        if op == "GET_PAPER":
            return ("now", self.ack(seq, paper=self.paper))

        if op == "SAVE":
            if not isinstance(seq, int):
                return ("now", self.err("SAVE needs integer seq", seq))
            if self.remaining_ms() <= 0:
                return ("now", self.err("time is over", seq))
            if not self.limits.save_allowed(st.token):
                self.m.inc("save_rate_limited")
                return ("now", self.err("too many saves, slow down", seq, op="BUSY", retry_after_ms=500))
            qid = int(msg.get("qid", 0))
            answer = str(msg.get("answer", ""))[:8000]

            def finish(res):
                if res == "SUBMITTED":
                    return self.err("already submitted", seq)
                self.m.inc("saves_dup" if res == "DUPLICATE" else "saves")
                return self.ack(seq, dup=(res == "DUPLICATE"))
            return ("wait", self.store.call("save", st.student, seq, qid, answer), finish)

        if op == "SUBMIT":
            if time.time() > self.exam_end + self.submit_grace:
                return ("now", self.err("deadline passed", seq))

            def finish(res):
                self.m.inc("submits_dup" if res == "DUPLICATE" else "submits")
                return self.ack(seq, dup=(res == "DUPLICATE"))
            return ("wait", self.store.call("submit", st.student, seq), finish)

        return ("now", self.err("unknown op", seq))

    def _resume_ok(self, st, token, student, seq):
        reason = self.limits.on_login(st.ip, token)
        if reason:
            return ("now", self.err(reason, seq))
        st.token, st.student = token, student
        self.tokens[token] = student
        self.m.inc("resumes")

        def finish(held):
            return self.ack(seq, held_seqs=held["seqs"], submitted=held["submitted"])
        return ("wait", self.store.call("held", student), finish)

    def after_lookup(self, st, token, student, seq):
        if student is None:
            return ("now", self.err("unknown session, please LOGIN again", seq))
        return self._resume_ok(st, token, student, seq)
