"""Runs one experiment configuration several times and stores a summary.

usage: python3 experiments/run.py E1   (or E2 ... E8, or ALL)
Each run: start server -> sample /proc (CPU, RSS, threads, fds, TIME_WAIT,
listen overflows) -> run loadgen -> verify DB -> stop server.
"""
import json
import math
import os
import random
import shutil
import statistics as stats
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results")
RAW = os.path.join(OUT, "raw")
sys.path.insert(0, ROOT)
from verify import verify  # noqa: E402

PY = sys.executable
PORT = 9300


# ---------------- kernel counters ----------------
def netstat():
    d = {}
    for f in ("/proc/net/netstat", "/proc/net/snmp"):
        lines = open(f).read().splitlines()
        for a, b in zip(lines[::2], lines[1::2]):
            ks, vs = a.split()[1:], b.split()[1:]
            pre = a.split()[0]
            for k, v in zip(ks, vs):
                try:
                    d[pre + k] = int(v)
                except ValueError:
                    pass
    return d


def tcp_states(port):
    """Counts TIME_WAIT sockets, split into server side (local port = server port)
    and client side."""
    srv = cli = 0
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            for line in open(f).read().splitlines()[1:]:
                p = line.split()
                if p[3] == "06":
                    lport = int(p[1].split(":")[1], 16)
                    if lport == port:
                        srv += 1
                    else:
                        cli += 1
        except FileNotFoundError:
            pass
    return srv, cli


class Sampler(threading.Thread):
    def __init__(self, pid, port):
        super().__init__(daemon=True)
        self.pid, self.port = pid, port
        self.stop = False
        self.rows = []

    def run(self):
        hz = os.sysconf("SC_CLK_TCK")
        t0 = time.time()
        while not self.stop:
            try:
                st = open(f"/proc/{self.pid}/stat").read().split(")")[1].split()
                cpu = (int(st[11]) + int(st[12])) / hz
                status = open(f"/proc/{self.pid}/status").read()
                rss = int([l for l in status.splitlines() if l.startswith("VmRSS")][0].split()[1])
                thr = int([l for l in status.splitlines() if l.startswith("Threads")][0].split()[1])
                fds = len(os.listdir(f"/proc/{self.pid}/fd"))
                tw_s, tw_c = tcp_states(self.port)
                self.rows.append({"t": time.time() - t0, "cpu_s": cpu, "rss_kb": rss, "threads": thr,
                                  "fds": fds, "tw_server": tw_s, "tw_client": tw_c})
            except (FileNotFoundError, ProcessLookupError, IndexError):
                pass
            time.sleep(0.5)


# ---------------- helpers ----------------
def pct(xs, p):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p / 100 * (len(xs) - 1))))]


def jain(xs):
    xs = [x for x in xs if x is not None]
    return (sum(xs) ** 2) / (len(xs) * sum(x * x for x in xs)) if xs else None


def ci95(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return (xs[0] if xs else None, 0.0)
    t = {2: 12.71, 3: 4.30, 4: 3.18, 5: 2.78, 6: 2.57}.get(len(xs), 2.0)
    return (stats.mean(xs), t * stats.stdev(xs) / math.sqrt(len(xs)))


def start_server(model, db, extra, metrics):
    cmd = [PY, os.path.join(ROOT, f"server_{model}.py"), "--port", str(PORT), "--db", db,
           "--metrics", metrics] + extra
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(metrics + ".err", "w"))
    time.sleep(1.2)
    return p


def summarize(lg, samp, ns0, ns1, ver):
    cl = lg["clients"]
    saves = [x for c in cl for x in c["save_s"]]
    logins = [c["login_s"] for c in cl if c["login_s"] is not None]
    conn = [x for c in cl for x in c["connect_times"]]
    subs = [c["submit_s"] for c in cl if c.get("submit_s") is not None]
    sub_sent = [c["submit_sent"] for c in cl if c.get("submit_sent")]
    sub_done = [c["submit_done"] for c in cl if c.get("submit_done")]
    per_client_save = [stats.mean(c["save_s"]) for c in cl if c["save_s"]]
    d = lambda k: ns1.get(k, 0) - ns0.get(k, 0)  # noqa: E731
    wall = lg["wall_end"] - lg["wall_start"]
    cpu = (samp[-1]["cpu_s"] - samp[0]["cpu_s"]) if len(samp) > 1 else None
    ms = lambda x: None if x is None else round(x * 1000, 2)  # noqa: E731
    return {
        "clients": len(cl),
        "gave_up": sum(1 for c in cl if c.get("gave_up")),
        "login_p50_ms": ms(pct(logins, 50)), "login_p95_ms": ms(pct(logins, 95)),
        "login_p99_ms": ms(pct(logins, 99)), "login_max_ms": ms(max(logins) if logins else None),
        "connect_attempt_fail": sum(c["connect_fail"] for c in cl),
        "connect_total": len(conn),
        "connect_over_0_9s": sum(1 for x in conn if x > 0.9),
        "connect_over_2_9s": sum(1 for x in conn if x > 2.9),
        "fail_rate_pct": 100 * sum(1 for c in cl if c.get("gave_up") or c["login_s"] is None) / max(1, len(cl)),
        "save_n": len(saves),
        "save_mean_ms": ms(stats.mean(saves) if saves else None),
        "save_p50_ms": ms(pct(saves, 50)), "save_p95_ms": ms(pct(saves, 95)), "save_p99_ms": ms(pct(saves, 99)),
        "submit_p50_ms": ms(pct(subs, 50)), "submit_p95_ms": ms(pct(subs, 95)),
        "submit_p99_ms": ms(pct(subs, 99)), "submit_max_ms": ms(max(subs) if subs else None),
        "submit_ok": sum(1 for c in cl if c["submit_ok"]),
        "submit_window_s": round(max(sub_done) - min(sub_sent), 2) if sub_sent else None,
        "jain_save": jain(per_client_save),
        "reconnects": sum(c["reconnects"] for c in cl), "busy": sum(c["busy"] for c in cl),
        "errors": sum(c["errors"] for c in cl),
        "slow_hold_mean_s": round(stats.mean(lg["slow_hold_s"]), 2) if lg["slow_hold_s"] else None,
        "cpu_pct": round(100 * cpu / wall, 1) if cpu is not None else None,
        "rss_peak_mb": round(max(r["rss_kb"] for r in samp) / 1024, 1) if samp else None,
        "threads_peak": max(r["threads"] for r in samp) if samp else None,
        "fds_peak": max(r["fds"] for r in samp) if samp else None,
        "tw_server_peak": max(r["tw_server"] for r in samp) if samp else None,
        "tw_client_peak": max(r["tw_client"] for r in samp) if samp else None,
        "ListenOverflows": d("TcpExt:ListenOverflows"), "ListenDrops": d("TcpExt:ListenDrops"),
        "SyncookiesSent": d("TcpExt:SyncookiesSent"), "TCPReqQFullDrop": d("TcpExt:TCPReqQFullDrop"),
        "RetransSegs": d("Tcp:RetransSegs"), "TCPSynRetrans": d("TcpExt:TCPSynRetrans"),
        "TCPDelivered": d("TcpExt:TCPDelivered"),
        **{"verify_" + k: v for k, v in ver.items()},
    }


def run_once(name, model, server_extra, lg_args, seed, crash_at=None, crash_down=2.0):
    tag = f"{name}_s{seed}"
    db = f"/tmp/exam_{tag}.db"
    for suf in ("", "-wal", "-shm"):
        if os.path.exists(db + suf):
            os.remove(db + suf)
    metrics = os.path.join(RAW, tag + ".metrics.jsonl")
    lg_out = os.path.join(RAW, tag + ".loadgen.json")
    if os.path.exists(metrics):
        os.remove(metrics)
    srv = start_server(model, db, server_extra, metrics)
    samp = Sampler(srv.pid, PORT)
    samp.start()
    ns0 = netstat()
    lg = subprocess.Popen([PY, os.path.join(ROOT, "loadgen", "loadgen.py"), "--port", str(PORT),
                           "--seed", str(seed), "--out", lg_out, "--tag", tag] + lg_args,
                          stdout=subprocess.DEVNULL)
    crash_info = None
    if crash_at is not None:
        time.sleep(crash_at)
        srv.kill()                                  # crash: SIGKILL, no clean shutdown
        srv.wait()
        t_kill = time.time()
        time.sleep(crash_down)
        srv = start_server(model, db, server_extra, metrics)
        samp.pid = srv.pid
        crash_info = {"killed_at": t_kill, "restarted_at": time.time()}
    lg.wait()
    ns1 = netstat()
    samp.stop = True
    time.sleep(0.6)
    srv.kill()
    srv.wait()
    if crash_info:   # recovery time: restart -> connections back to 95 % of peak
        rows = [json.loads(l) for l in open(metrics)]
        peak = max(r.get("conns", 0) for r in rows if r["t"] < crash_info["killed_at"])
        after = [r for r in rows if r["t"] > crash_info["restarted_at"] and r.get("conns", 0) >= 0.95 * peak]
        crash_info["recovery_s"] = round(after[0]["t"] - crash_info["restarted_at"], 1) if after else None
        crash_info["peak_conns"] = peak
    ver = verify(db, lg_out)
    lgd = json.load(open(lg_out))
    s = summarize(lgd, samp.rows, ns0, ns1, ver)
    if crash_info:
        s["recovery_s"] = crash_info["recovery_s"]
    json.dump(samp.rows, open(os.path.join(RAW, tag + ".proc.json"), "w"))
    time.sleep(1.0)
    return s


def run_config(exp, name, model, server_extra, lg_args, reps=5, **kw):
    runs = []
    for r in range(reps):
        s = run_once(f"{exp}_{name}", model, server_extra, lg_args, seed=100 + r, **kw)
        runs.append(s)
        print(exp, name, "rep", r, {k: s[k] for k in ("login_p95_ms", "save_p99_ms", "submit_max_ms",
                                                      "gave_up", "verify_lost_acked")}, flush=True)
    agg = {}
    for k in runs[0]:
        vals = [x[k] for x in runs]
        if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals if v is not None) \
                and any(v is not None for v in vals):
            m, h = ci95(vals)
            agg[k] = {"mean": m, "ci95": h}
        else:
            agg[k] = vals
    res = {"exp": exp, "name": name, "model": model, "server_extra": server_extra, "lg_args": lg_args,
           "runs": runs, "agg": agg}
    path = os.path.join(OUT, f"{exp}.jsonl")
    with open(path, "a") as fh:
        fh.write(json.dumps(res) + "\n")
    return res


# ---------------- experiment definitions ----------------
def E1():
    for model in ("threaded", "async"):
        for n in (100, 500, 1000, 2000):
            run_config("E1", f"{model}_{n}", model, [],
                       ["--clients", str(n), "--arrival", "5", "--duration", "12", "--save-interval", "2",
                        "--hb-interval", "4", "--no-submit"])


def E2():
    base = ["--clients", "2000", "--duration", "2", "--no-submit", "--save-interval", "30", "--hb-interval", "20"]
    for backlog, arrival in ((4096, 60), (4096, 10), (128, 10), (4096, 1), (128, 1), (16, 1)):
        run_config("E2", f"backlog{backlog}_T{arrival}", "async", ["--backlog", str(backlog)],
                   base + ["--arrival", str(arrival)])


def E3():
    base = ["--clients", "2000", "--arrival", "10", "--duration", "5", "--save-interval", "30",
            "--hb-interval", "20", "--deadline-window", "5", "--get-paper", "0"]
    for flush in ("per_save", "group"):
        run_config("E3", f"{flush}_nodelay1", "async", ["--flush", flush], base)
    run_config("E3", "group_split_nodelay0", "async", ["--flush", "group", "--nodelay", "0"],
               base + ["--split-writes", "1", "--nodelay", "0"])


def E4():
    base = ["--clients", "300", "--arrival", "2", "--duration", "15", "--save-interval", "0.5",
            "--hb-interval", "1", "--no-submit", "--get-paper", "0"]
    run_config("E4", "persistent", "async", ["--save-rate", "10"], base)
    run_config("E4", "perreq_client_closes", "async", ["--save-rate", "10"], base + ["--mode", "per-request"])
    run_config("E4", "perreq_server_closes", "async", ["--save-rate", "10"],
               base + ["--mode", "per-request", "--server-closes", "1"])


def E5():
    base = ["--clients", "2000", "--arrival", "10", "--duration", "50", "--save-interval", "5",
            "--hb-interval", "10", "--disconnect-prob", "0.05", "--offline", "3", "--deadline-window", "5",
            "--get-paper", "0"]
    run_config("E5", "disconnects_only", "async", [], base)
    run_config("E5", "disconnects_plus_crash", "async", [], base, crash_at=30, crash_down=2.0)


def E7():
    base = ["--clients", "2000", "--arrival", "10", "--duration", "15", "--save-interval", "5",
            "--hb-interval", "10", "--no-submit", "--get-paper", "0", "--nat-share", "0.5"]
    run_config("E7", "slow_defended_async", "async", ["--read-timeout", "10", "--prelogin-timeout", "15"],
               base + ["--slow", "1000", "--slow-interval", "1"], reps=3)
    run_config("E7", "slow_undefended_async", "async", ["--read-timeout", "100000", "--prelogin-timeout", "100000"],
               base + ["--slow", "1000", "--slow-interval", "1"], reps=3)
    run_config("E7", "slow_undefended_threaded", "threaded",
               ["--read-timeout", "100000", "--prelogin-timeout", "100000"], base + ["--slow", "1000", "--slow-interval", "1"], reps=3)
    run_config("E7", "nat_tokenaware_limit300", "async", ["--max-prelogin-per-ip", "300"], base, reps=3)
    run_config("E7", "nat_naive_ip_limit300", "async", ["--max-prelogin-per-ip", "300", "--naive-ip-limit", "1"],
               base, reps=3)


def E8():
    base = ["--clients", "300", "--arrival", "2", "--duration", "12", "--save-interval", "0.5",
            "--hb-interval", "5", "--no-submit", "--get-paper", "0"]
    run_config("E8", "onewrite_nodelay0", "async", ["--save-rate", "10", "--nodelay", "0"],
               base + ["--nodelay", "0"])
    run_config("E8", "split_nodelay0", "async", ["--save-rate", "10", "--nodelay", "0"],
               base + ["--split-writes", "1", "--nodelay", "0"])
    run_config("E8", "split_nodelay1", "async", ["--save-rate", "10"], base + ["--split-writes", "1"])


if __name__ == "__main__":
    os.makedirs(RAW, exist_ok=True)
    which = sys.argv[1:] or ["ALL"]
    if which == ["ALL"]:
        which = ["E1", "E2", "E3", "E4", "E5", "E7", "E8"]
    for e in which:
        t = time.time()
        globals()[e]()
        print(f"== {e} finished in {time.time() - t:.0f}s", flush=True)
