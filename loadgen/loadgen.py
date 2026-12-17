"""Client simulator for the exam server.

Models: start-of-exam arrival burst, periodic auto-save, heartbeats, random
disconnects with RESUME, slow clients, and the deadline SUBMIT spike.
Clients are spread over several source addresses (127.x.y.z on loopback, or
real aliases in a lab); a share of them sits behind one "NAT" address.
"""
import argparse
import asyncio
import json
import random
import socket
import struct
import sys
import time

sys.path.insert(0, __file__.rsplit("/", 2)[0])
from protocol import HDR, MAX_RESPONSE, encode  # noqa: E402


def args_():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--clients", type=int, default=2000)
    p.add_argument("--arrival", type=float, default=60.0, help="logins spread over this many seconds")
    p.add_argument("--duration", type=float, default=60.0, help="steady phase length (s)")
    p.add_argument("--save-interval", type=float, default=30.0)
    p.add_argument("--hb-interval", type=float, default=20.0)
    p.add_argument("--disconnect-prob", type=float, default=0.0, help="chance per save of losing the link")
    p.add_argument("--offline", type=float, default=3.0, help="max seconds offline after a disconnect")
    p.add_argument("--deadline-window", type=float, default=5.0, help="SUBMITs spread over this window")
    p.add_argument("--no-submit", action="store_true")
    p.add_argument("--get-paper", type=int, default=1)
    p.add_argument("--nodelay", type=int, default=1)
    p.add_argument("--split-writes", type=int, default=0, help="send header and body in two writes")
    p.add_argument("--mode", choices=["persistent", "per-request"], default="persistent")
    p.add_argument("--server-closes", type=int, default=0, help="per-request: server closes first")
    p.add_argument("--nat-share", type=float, default=0.5, help="fraction of clients behind one NAT IP")
    p.add_argument("--nat-groups", type=int, default=1, help="number of lab NAT addresses")
    p.add_argument("--slow", type=int, default=0, help="extra slow 'trickle' clients")
    p.add_argument("--slow-interval", type=float, default=5.0)
    p.add_argument("--req-timeout", type=float, default=15.0)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", default="loadgen_out.json")
    p.add_argument("--tag", default="")
    return p.parse_args()


class Client:
    def __init__(self, i, cfg, src_ip, rng, t_steady_end):
        self.i, self.cfg, self.src, self.rng = i, cfg, src_ip, rng
        self.student = f"S{i:05d}"
        self.reader = self.writer = None
        self.token = None
        self.seq = 0
        self.kill_after_send = False
        self.t_steady_end = t_steady_end
        self.r = {"id": self.student, "src": src_ip, "connect_times": [], "connect_fail": 0,
                  "login_s": None, "paper_s": None, "save_s": [], "hb_s": [], "submit_s": None,
                  "submit_ok": False, "acked": [], "reconnects": 0, "busy": 0, "errors": 0,
                  "resume_held_ok": True}

    # ---------- transport ----------
    async def _open(self):
        t0 = time.perf_counter()
        r, w = await asyncio.wait_for(
            asyncio.open_connection(self.cfg.host, self.cfg.port, local_addr=(self.src, 0)), 30)
        self.r["connect_times"].append(time.perf_counter() - t0)
        s = w.get_extra_info("socket")
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1 if self.cfg.nodelay else 0)
        self.reader, self.writer = r, w

    def _drop(self, abort=False):
        if self.writer:
            try:
                if abort:
                    self.writer.transport.abort()
                else:
                    self.writer.close()
            except Exception:  # noqa: BLE001
                pass
        self.reader = self.writer = None

    async def _rpc(self, msg):
        data = encode(msg)
        if self.cfg.split_writes:
            self.writer.write(data[:HDR.size])
            await self.writer.drain()
            self.writer.write(data[HDR.size:])
        else:
            self.writer.write(data)
        await self.writer.drain()
        if self.kill_after_send:            # request reached the server but the ACK is "lost"
            self.kill_after_send = False
            self._drop(abort=True)
            await asyncio.sleep(self.rng.uniform(0.5, self.cfg.offline))
            raise ConnectionError("simulated loss after send")

        async def rd():
            hdr = await self.reader.readexactly(HDR.size)
            (n,) = HDR.unpack(hdr)
            if n > MAX_RESPONSE:
                raise ConnectionError("response too large")
            return json.loads(await self.reader.readexactly(n))
        return await asyncio.wait_for(rd(), self.cfg.req_timeout)

    # ---------- session handling ----------
    async def _connect_and_auth(self):
        """Connect (with exponential backoff + jitter) and LOGIN or RESUME."""
        delay = 0.5
        for attempt in range(12):
            try:
                await self._open()
                if self.token is None:
                    resp = await self._rpc({"op": "LOGIN", "seq": None, "student": self.student})
                    if resp["op"] == "ACK":
                        self.token = resp["token"]
                        return
                else:
                    resp = await self._rpc({"op": "RESUME", "seq": None, "token": self.token})
                    if resp["op"] == "ACK":
                        self.r["reconnects"] += 1
                        held = set(resp.get("held_seqs", []))
                        if not all(a[0] in held for a in self.r["acked"]):
                            self.r["resume_held_ok"] = False
                        return
                    if "unknown session" in resp.get("reason", ""):
                        self.token = None
                if resp["op"] == "BUSY":
                    self.r["busy"] += 1
                self._drop()
            except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError):
                self.r["connect_fail"] += 1
                self._drop(abort=True)
            await asyncio.sleep(delay * self.rng.uniform(0.5, 1.5))
            delay = min(delay * 2, 8.0)
        raise ConnectionError("gave up connecting")

    async def reliable(self, msg):
        """Send a request until it is ACKed. Same seq on every retry, so the
        server can drop duplicates (idempotency)."""
        delay = 0.5
        for attempt in range(15):
            try:
                if self.writer is None:
                    await self._connect_and_auth()
                m = dict(msg)
                if self.cfg.mode == "per-request" and self.cfg.server_closes:
                    m["close"] = True
                t0 = time.perf_counter()
                resp = await self._rpc(m)
                dt = time.perf_counter() - t0
                if self.cfg.mode == "per-request":
                    self._drop()
                if resp["op"] == "BUSY":
                    self.r["busy"] += 1
                    await asyncio.sleep(resp.get("retry_after_ms", 500) / 1000 * self.rng.uniform(0.5, 1.5))
                    continue
                return resp, dt
            except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError):
                self.r["errors"] += 1
                self._drop(abort=True)
                await asyncio.sleep(delay * self.rng.uniform(0.5, 1.5))
                delay = min(delay * 2, 8.0)
        raise ConnectionError("request failed")

    # ---------- behaviour ----------
    async def run(self, start_at, submit_at):
        loop = asyncio.get_running_loop()
        await asyncio.sleep(max(0, start_at - loop.time()))
        try:
            t0 = time.perf_counter()
            await self._connect_and_auth()
            self.r["login_s"] = time.perf_counter() - t0
            if self.cfg.mode == "per-request":
                self._drop()
            if self.cfg.get_paper:
                resp, dt = await self.reliable({"op": "GET_PAPER", "seq": None})
                self.r["paper_s"] = dt
            next_save = loop.time() + self.rng.uniform(0, self.cfg.save_interval)
            next_hb = loop.time() + self.rng.uniform(0, self.cfg.hb_interval)
            while True:
                nxt = min(next_save, next_hb)
                if nxt >= self.t_steady_end:
                    break
                await asyncio.sleep(max(0, nxt - loop.time()))
                if next_save <= next_hb:
                    next_save += self.cfg.save_interval * self.rng.uniform(0.9, 1.1)
                    if self.rng.random() < self.cfg.disconnect_prob and self.writer is not None:
                        if self.rng.random() < 0.5:
                            self._drop(abort=True)                   # link lost before the SAVE
                            await asyncio.sleep(self.rng.uniform(0.5, self.cfg.offline))
                        else:
                            self.kill_after_send = True              # link lost after SAVE was sent
                    self.seq += 1
                    qid = self.rng.randint(1, 40)
                    ans = f"{self.student}-q{qid}-s{self.seq}-" + "x" * self.rng.randint(20, 400)
                    resp, dt = await self.reliable({"op": "SAVE", "seq": self.seq, "qid": qid, "answer": ans})
                    if resp["op"] == "ACK":
                        self.r["save_s"].append(dt)
                        self.r["acked"].append([self.seq, qid, ans])
                else:
                    next_hb += self.cfg.hb_interval
                    if self.cfg.mode == "persistent":
                        resp, dt = await self.reliable({"op": "HEARTBEAT", "seq": None})
                        self.r["hb_s"].append(dt)
            if not self.cfg.no_submit:
                await asyncio.sleep(max(0, submit_at - loop.time()))
                self.seq += 1
                self.r["submit_sent"] = time.time()
                resp, dt = await self.reliable({"op": "SUBMIT", "seq": self.seq})
                self.r["submit_done"] = time.time()
                self.r["submit_s"] = dt
                self.r["submit_ok"] = resp["op"] == "ACK"
        except ConnectionError:
            self.r["gave_up"] = True
        finally:
            self._drop()                     # the client closes first -> TIME_WAIT on client side
        return self.r


async def slow_client(cfg, i, src):
    """Opens a connection and trickles one byte at a time (slowloris-style)."""
    t0 = time.perf_counter()
    try:
        r, w = await asyncio.open_connection(cfg.host, cfg.port, local_addr=(src, 0))
        payload = encode({"op": "LOGIN", "seq": None, "student": f"SLOW{i}"})
        for b in payload:
            w.write(bytes([b]))
            await w.drain()
            try:
                data = await asyncio.wait_for(r.read(1), cfg.slow_interval)
                if data == b"":
                    break
            except asyncio.TimeoutError:
                pass
        w.close()
    except (OSError, ConnectionError):
        pass
    return time.perf_counter() - t0


def src_for(i, cfg):
    n_nat = int(cfg.clients * cfg.nat_share)
    if i < n_nat:
        return f"127.0.{2 + i % cfg.nat_groups}.1"     # lab clients sharing NAT address(es)
    j = i - n_nat
    return f"127.1.{j // 250}.{j % 250 + 1}"           # home / mobile clients, one address each


async def main():
    cfg = args_()
    rng = random.Random(cfg.seed)
    loop = asyncio.get_running_loop()
    t0 = loop.time() + 1.0
    steady_end = t0 + cfg.arrival + cfg.duration
    clients, tasks = [], []
    for i in range(cfg.clients):
        c = Client(i, cfg, src_for(i, cfg), random.Random(rng.random()), steady_end)
        start_at = t0 + rng.uniform(0, cfg.arrival)
        submit_at = steady_end + rng.uniform(0, cfg.deadline_window)
        clients.append(c)
        tasks.append(asyncio.create_task(c.run(start_at, submit_at)))
    slow_tasks = [asyncio.create_task(slow_client(cfg, k, f"127.3.0.{k % 250 + 1}")) for k in range(cfg.slow)]
    wall0 = time.time()
    results = await asyncio.gather(*tasks)
    slow_res = await asyncio.gather(*slow_tasks)
    out = {"config": vars(cfg), "wall_start": wall0, "wall_end": time.time(),
           "clients": results, "slow_hold_s": slow_res}
    with open(cfg.out, "w") as fh:
        json.dump(out, fh)
    print(f"done {cfg.tag}: {len(results)} clients -> {cfg.out}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
