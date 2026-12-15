"""Message format and framing.

Every message is: 4-byte big-endian length, then a UTF-8 JSON body.
Requests:  {"op": "LOGIN"|"GET_PAPER"|"SAVE"|"HEARTBEAT"|"SUBMIT"|"RESUME", ...}
Responses: {"op": "ACK"|"ERR"|"BUSY", "seq": <echoed seq or null>, "remaining_ms": <int>, ...}
"""
import json
import struct

HDR = struct.Struct("!I")
MAX_REQUEST = 64 * 1024        # largest message a client may send
MAX_RESPONSE = 2 * 1024 * 1024  # largest message a client will accept (paper download)

OPS = {"LOGIN", "GET_PAPER", "SAVE", "HEARTBEAT", "SUBMIT", "RESUME"}


class FrameError(Exception):
    pass


def encode(msg: dict) -> bytes:
    body = json.dumps(msg, separators=(",", ":")).encode()
    return HDR.pack(len(body)) + body


def decode_body(body: bytes) -> dict:
    try:
        msg = json.loads(body)
    except ValueError as e:
        raise FrameError("bad json") from e
    if not isinstance(msg, dict):
        raise FrameError("not an object")
    return msg


class Decoder:
    """Incremental decoder for a byte stream: copes with partial reads and
    several messages arriving in one recv()."""

    def __init__(self, limit=MAX_REQUEST):
        self.buf = bytearray()
        self.limit = limit

    def feed(self, data: bytes):
        self.buf += data
        out = []
        while True:
            if len(self.buf) < HDR.size:
                return out
            (n,) = HDR.unpack_from(self.buf)
            if n > self.limit:
                raise FrameError("message too large")
            if len(self.buf) < HDR.size + n:
                return out
            body = bytes(self.buf[HDR.size:HDR.size + n])
            del self.buf[:HDR.size + n]
            out.append(decode_body(body))

    def pending(self) -> bool:
        return len(self.buf) > 0


def recv_exact(sock, n: int) -> bytes:
    """Blocking read of exactly n bytes (handles partial reads)."""
    chunks = bytearray()
    while len(chunks) < n:
        part = sock.recv(n - len(chunks))
        if not part:
            raise ConnectionError("peer closed")
        chunks += part
    return bytes(chunks)
