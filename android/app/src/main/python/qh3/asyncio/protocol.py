"""Stub qh3.asyncio.protocol."""
from typing import Any, Callable

QuicStreamHandler = Callable[..., Any]

class QuicConnectionProtocol:
    def __init__(self, *args, **kwargs):
        pass
