"""Stub qh3.asyncio.client."""
from contextlib import asynccontextmanager

@asynccontextmanager
async def connect(*args, **kwargs):
    raise NotImplementedError("QUIC tunnels are not used in MirrOS-Android userspace TCP mode")
    yield
