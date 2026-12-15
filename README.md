# Scalable Online-Exam Server (Assignment 3)

Group: Mohid Bin Zubair, Muhammad Hassan

## Files
| File | What it does |
|---|---|
| `protocol.py` | Length-prefixed JSON framing (4-byte length + JSON), partial-read safe decoder |
| `server_threaded.py` | V1: thread-per-connection server |
| `server_async.py` | V3: event-driven server (asyncio / epoll) |
| `session.py` | Request logic, session tokens, RESUME, idempotency |
| `store.py` | SQLite WAL + `synchronous=FULL`, single writer thread, per-save or group commit |
| `limits.py` | Global connection cap, in-flight cap, per-IP pre-login limit, per-session limits |
| `metrics.py` | Counters and per-second latency percentiles as JSON lines |
| `loadgen/loadgen.py` | Client simulator: burst, auto-save, heartbeat, disconnects, lost ACKs, deadline spike, slow clients, NAT groups |
| `verify.py` | Checks lost / wrong / duplicate answers after a run |
| `experiments/run.py` | Runs E1–E8 (5 repetitions), samples `/proc`, writes `results/` |
| `labnet/` | `tc` path profiles and recommended `sysctl` values for the isolated lab |
| `tests/` | Unit tests |

## Quick start
```bash
ulimit -n 20000
python3 server_async.py --port 9000 --db exam.db --metrics metrics.jsonl
python3 loadgen/loadgen.py --port 9000 --clients 2000 --arrival 60 --duration 120
python3 verify.py exam.db loadgen_out.json
```
Reproduce everything: `./run_all.sh`.

Security tests (SYN flood) must only be run inside the isolated lab network.
