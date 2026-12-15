"""Command-line options and object wiring shared by both servers."""
import argparse
import socket

from limits import Limits
from metrics import Metrics
from session import ExamCore
from store import Store


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=9000)
    p.add_argument("--backlog", type=int, default=4096)
    p.add_argument("--db", default="exam.db")
    p.add_argument("--flush", choices=["per_save", "group"], default="group")
    p.add_argument("--nodelay", type=int, default=1)
    p.add_argument("--prelogin-timeout", type=float, default=15.0)
    p.add_argument("--idle-timeout", type=float, default=75.0)   # heartbeat every 20 s -> about 3 missed beats
    p.add_argument("--read-timeout", type=float, default=10.0)   # a started message must finish within this
    p.add_argument("--ka-idle", type=int, default=60)
    p.add_argument("--ka-intvl", type=int, default=10)
    p.add_argument("--ka-cnt", type=int, default=3)
    p.add_argument("--exam-seconds", type=float, default=3 * 3600)
    p.add_argument("--max-conns", type=int, default=4000)
    p.add_argument("--max-prelogin-per-ip", type=int, default=300)
    p.add_argument("--login-rate-per-ip", type=float, default=100.0)
    p.add_argument("--login-burst-per-ip", type=int, default=400)
    p.add_argument("--save-rate", type=float, default=2.0)
    p.add_argument("--save-burst", type=int, default=10)
    p.add_argument("--max-inflight", type=int, default=3000)
    p.add_argument("--naive-ip-limit", type=int, default=0, help="compare: per-IP limit on ALL connections")
    p.add_argument("--metrics", default=None)
    return p.parse_args()


def build(args):
    store = Store(args.db, mode=args.flush)
    limits = Limits(max_conns=args.max_conns, max_prelogin_per_ip=args.max_prelogin_per_ip,
                    login_rate_per_ip=args.login_rate_per_ip, login_burst_per_ip=args.login_burst_per_ip,
                    save_rate_per_session=args.save_rate, save_burst_per_session=args.save_burst,
                    max_inflight=args.max_inflight, naive_ip_limit=bool(args.naive_ip_limit))
    gauges = {"conns": lambda: limits.conns, "inflight": lambda: limits.inflight,
              "store_queue": store.qsize, "commits": lambda: store.commits}
    metrics = Metrics(args.metrics, gauges)
    core = ExamCore(store, limits, metrics, exam_seconds=args.exam_seconds)
    return store, limits, metrics, core


def tune_socket(sock, args):
    # set explicitly both ways: asyncio turns TCP_NODELAY on by default
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1 if args.nodelay else 0)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE, args.ka_idle)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL, args.ka_intvl)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT, args.ka_cnt)
