"""UUIDv7 (ADR-0009). The database also has ctx.uuid_v7() as the column default."""

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    ms = time.time_ns() // 1_000_000
    rand = bytearray(os.urandom(10))
    b = ms.to_bytes(6, "big") + bytes(rand)
    b = bytearray(b)
    b[6] = (b[6] & 0x0F) | 0x70
    b[8] = (b[8] & 0x3F) | 0x80
    return uuid.UUID(bytes=bytes(b))
