"""HTTP framing shared by MirrOS routes and the WebSocket upgrade.

Unknown routes are passed through before reading any headers or payload. The
device backend remains responsible for its own endpoints and access policy.
"""

import asyncio

MAX_HEADERS = 32 * 1024
MAX_BODY = 64 * 1024


class PrefixedReader:
    """Return a peeked request line before delegating to the original stream."""

    def __init__(self, line, reader):
        self.line, self.reader = line, reader

    async def readline(self):
        if self.line:
            nl = self.line.find(b'\n')
            if nl >= 0:
                out = self.line[:nl + 1]
                self.line = self.line[nl + 1:] or None
                return out
            out, self.line = self.line, None
            return out
        return await self.reader.readline()

    def __getattr__(self, name):
        return getattr(self.reader, name)


def _error(status: bytes) -> bytes:
    return b'HTTP/1.1 ' + status + b'\r\nContent-Length: 0\r\nConnection: close\r\n\r\n'


async def _headers(reader):
    headers = {}
    remaining = MAX_HEADERS
    while True:
        line = await reader.readline()
        remaining -= len(line)
        if remaining < 0 or not line.endswith(b'\r\n'):
            raise ValueError('Invalid or oversized headers')
        if line == b'\r\n':
            return headers
        name, sep, value = line[:-2].partition(b':')
        if not sep or not name or name.strip() != name:
            raise ValueError('Malformed header')
        key = name.decode('ascii').lower()
        if key in headers and key in ('content-length', 'host', 'origin', 'authorization'):
            raise ValueError('Ambiguous request')
        headers[key] = value.decode('latin-1').strip()


async def read_payload(reader, writer, authorize, *, allow_body):
    """Return headers and body, or respond and close before dispatch on failure."""
    try:
        headers = await _headers(reader)
        refusal = authorize(headers)
        if refusal is None:
            length = headers.get('content-length', '0')
            if 'transfer-encoding' in headers or not length.isascii() or not length.isdecimal():
                raise ValueError('Unsupported request framing')
            size = int(length)
            if size and not allow_body:
                raise ValueError('Unexpected request body')
            if size <= MAX_BODY:
                return headers, await reader.readexactly(size) if size else b''
            refusal = _error(b'413 Payload Too Large')
    except (ValueError, asyncio.IncompleteReadError):
        refusal = _error(b'400 Bad Request')
    writer.write(refusal)
    await writer.drain()
    writer.close()
    return None
