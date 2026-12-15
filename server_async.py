"""V3: event-driven server (asyncio, epoll underneath on Linux)."""
import asyncio
import time

from protocol import HDR, MAX_REQUEST, FrameError, decode_body, encode
from server_common import build, parse_args, tune_socket
from session import ConnState


async def read_msg(reader, first_timeout, read_timeout):
    first = await asyncio.wait_for(reader.readexactly(1), first_timeout)

    async def rest():
        hdr = first + await reader.readexactly(HDR.size - 1)
        (n,) = HDR.unpack(hdr)
        if n > MAX_REQUEST:
            raise FrameError("too large")
        return await reader.readexactly(n)
    return decode_body(await asyncio.wait_for(rest(), read_timeout))


async def run_async(core, st, r):
    if r[0] == "now":
        return r[1]
    if r[0] == "wait":
        return r[2](await asyncio.wrap_future(r[1]))
    student = await asyncio.wrap_future(r[1])
    return await run_async(core, st, core.after_lookup(st, r[2], student, r[3]))


def make_handler(args, core, limits, m):
    async def handler(reader, writer):
        ip = writer.get_extra_info("peername")[0]
        m.inc("accepts")
        reason = limits.on_connect(ip)
        if reason:
            m.inc("rejected_connect")
            writer.write(encode(core.err(reason, op="BUSY", retry_after_ms=2000)))
            writer.close()
            return
        st = ConnState(ip)
        try:
            tune_socket(writer.get_extra_info("socket"), args)
            while True:
                first_to = args.prelogin_timeout if st.token is None else args.idle_timeout
                msg = await read_msg(reader, first_to, args.read_timeout)
                t0 = time.perf_counter()
                if not limits.enter():
                    m.inc("rejected_inflight")
                    writer.write(encode(core.err("server busy", msg.get("seq"), op="BUSY", retry_after_ms=500)))
                    await writer.drain()
                    continue
                try:
                    resp = await run_async(core, st, core.handle(st, msg))
                finally:
                    limits.leave()
                writer.write(encode(resp))
                await writer.drain()
                m.observe(str(msg.get("op")), time.perf_counter() - t0)
                if msg.get("close"):          # per-request mode: server closes first
                    break
        except asyncio.TimeoutError:
            m.inc("closed_timeout")
        except FrameError:
            m.inc("closed_bad_frame")
        except (asyncio.IncompleteReadError, ConnectionError, OSError):
            m.inc("closed_peer")
        finally:
            limits.on_disconnect(st.ip, st.token)
            writer.close()
    return handler


async def main():
    args = parse_args()
    store, limits, m, core = build(args)
    server = await asyncio.start_server(make_handler(args, core, limits, m), args.host, args.port,
                                        backlog=args.backlog, reuse_address=True, limit=MAX_REQUEST + 16)
    print(f"async server on {args.port} backlog={args.backlog} flush={args.flush}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
