"""Unit tests: framing with partial reads, idempotent SAVE/SUBMIT, durability after restart."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from limits import Limits  # noqa: E402
from protocol import Decoder, FrameError, encode  # noqa: E402
from store import Store  # noqa: E402


class TestFraming(unittest.TestCase):
    def test_byte_by_byte(self):
        data = encode({"op": "SAVE", "seq": 1}) + encode({"op": "HEARTBEAT"})
        d, got = Decoder(), []
        for b in data:                       # worst case: one byte per recv()
            got += d.feed(bytes([b]))
        self.assertEqual([m["op"] for m in got], ["SAVE", "HEARTBEAT"])
        self.assertFalse(d.pending())

    def test_two_in_one_read(self):
        got = Decoder().feed(encode({"op": "A"}) + encode({"op": "B"}))
        self.assertEqual(len(got), 2)

    def test_oversize_rejected(self):
        with self.assertRaises(FrameError):
            Decoder(limit=10).feed(encode({"op": "x" * 50}))


class TestStore(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.db = os.path.join(self.dir, "t.db")

    def test_duplicate_save_and_submit(self):
        s = Store(self.db)
        self.assertEqual(s.call("save", "S1", 1, 5, "a").result(), "OK")
        self.assertEqual(s.call("save", "S1", 1, 5, "a").result(), "DUPLICATE")   # retry after lost ACK
        self.assertEqual(s.call("save", "S1", 2, 5, "b").result(), "OK")
        self.assertEqual(s.call("submit", "S1", 3).result(), "OK")
        self.assertEqual(s.call("submit", "S1", 3).result(), "DUPLICATE")
        self.assertEqual(s.call("save", "S1", 4, 5, "c").result(), "SUBMITTED")
        held = s.call("held", "S1").result()
        self.assertEqual(held["seqs"], [1, 2])

    def test_old_seq_does_not_overwrite_newer(self):
        s = Store(self.db)
        s.call("save", "S1", 5, 1, "new").result()
        s.call("save", "S1", 3, 1, "old").result()     # late retry of an older save
        import sqlite3
        ans = sqlite3.connect(self.db).execute("SELECT answer FROM answers WHERE student='S1' AND qid=1").fetchone()
        self.assertEqual(ans[0], "new")

    def test_survives_restart(self):
        s = Store(self.db, mode="per_save")
        s.call("login", "S1", "tok").result()
        s.call("save", "S1", 1, 1, "x").result()
        s2 = Store(self.db)                             # new process would open the same file
        self.assertEqual(s2.call("lookup", "tok").result(), "S1")
        self.assertEqual(s2.call("held", "S1").result()["seqs"], [1])


class TestLimits(unittest.TestCase):
    def test_nat_lab_not_locked_out(self):
        lim = Limits(max_prelogin_per_ip=3)
        for i in range(100):                            # 100 students behind one NAT IP, logging in one by one
            self.assertIsNone(lim.on_connect("10.0.0.1"))
            self.assertIsNone(lim.on_login("10.0.0.1", f"tok{i}"))
        self.assertEqual(lim.conns, 100)

    def test_naive_limit_locks_out_lab(self):
        lim = Limits(max_prelogin_per_ip=3, naive_ip_limit=True)
        ok = 0
        for i in range(100):
            if lim.on_connect("10.0.0.1") is None:
                lim.on_login("10.0.0.1", f"tok{i}")
                ok += 1
        self.assertEqual(ok, 3)


if __name__ == "__main__":
    unittest.main()
