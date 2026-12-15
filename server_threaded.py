"""V1: thread-per-connection server."""
import socket
import threading
import time

from protocol import HDR, MAX_REQUEST, FrameError, decode_body, encode
from server_common import build, parse_args, tune_socket
from session import ConnState

threading.stack_size(256 * 1024)   # 2,000 threads x 256 KB instead of 8 MB each


def read_msg(conn, first_timeout, read_timeout):
    """Wait up to first_timeout for the first byte; after that the whole
    message must arrive within read_timeout (stops slow 'trickle' clients)."""
    conn.settimeout(first_timeout)
    first = conn.recv(1)
    if not first:
        raise ConnectionError("peer closed")
    deadline = time.monotonic() + read_timeout
    buf = bytearray(first)

    def need(n):
        while len(buf) < n:
            left = deadline - time.monotonic()
            if left <= 0:
                raise socket.timeout("read timeout")
            conn.settimeout(left)
            part = conn.recv(n - len(buf))
            if not part:
                raise ConnectionError("peer closed")
            buf.extend(part)
    need(HDR.size)
    (n,) = HDR.unpack_from(buf)
    if n > MAX_REQUEST:
        raise FrameError("too large")
    need(HDR.size + n)
    return decode_body(bytes(buf[HDR.size:]))


def run_sync(core, st, r):
    if r[0] == "now":
        return r[1]
    if r[0] == "wait":
        return r[2](r[1].result(timeout=30))
    student = r[1].result(timeout=30)          # "lookup"
    return run_sync(core, st, core.after_lookup(st, r[2], student, r[3]))


def serve(conn, addr, args, core, limits, m):
    st = ConnState(addr[0])
    try:
        tune_socket(conn, args)
        while True:
            first_to = args.prelogin_timeout if st.token is None else args.idle_timeout
            msg = read_msg(conn, first_to, args.read_timeout)
            t0 = time.perf_counter()
            if not limits.enter():
                m.inc("rejected_inflight")
                conn.sendall(encode(core.err("server busy", msg.get("seq"), op="BUSY", retry_after_ms=500)))
                continue
            try:
                resp = run_sync(core, st, core.handle(st, msg))
            finally:
                limits.leave()
            conn.sendall(encode(resp))
            m.observe(str(msg.get("op")), time.perf_counter() - t0)
            if msg.get("close"):          # per-request mode: server closes first
                break
    except socket.timeout:
        m.inc("closed_timeout")
    except FrameError:
        m.inc("closed_bad_frame")
    except (ConnectionError, OSError):
        m.inc("closed_peer")
    finally:
        limits.on_disconnect(st.ip, st.token)
        conn.close()


def main():
    args = parse_args()
    store, limits, m, core = build(args)
    ls = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    ls.bind((args.host, args.port))
    ls.listen(args.backlog)
    print(f"threaded server on {args.port} backlog={args.backlog} flush={args.flush}", flush=True)
    while True:
        conn, addr = ls.accept()
        m.inc("accepts")
        reason = limits.on_connect(addr[0])
        if reason:
            m.inc("rejected_connect")
            try:
                conn.sendall(encode(core.err(reason, op="BUSY", retry_after_ms=2000)))
            finally:
                conn.close()
            continue
        try:
            threading.Thread(target=serve, args=(conn, addr, args, core, limits, m), daemon=True).start()
        except RuntimeError:          # cannot start a new thread
            m.inc("rejected_thread")
            limits.on_disconnect(addr[0], None)
            conn.close()


if __name__ == "__main__":
    main()
