"""One-time localhost bootstrap token and HttpOnly session cookie gate."""

import hmac
import secrets
import time
from typing import Callable, Mapping, Sequence
from urllib.parse import urlencode

COOKIE_NAME = "mirros_session"
_SAFE_LANGS = frozenset({"en", "es", "pt", "fr", "de"})
_SAFE_QUALITIES = frozenset({"economy", "balanced", "detail"})


class BootstrapTokenGate:
    """Single-use bootstrap token that exchanges for an HttpOnly session cookie."""

    def __init__(
        self,
        ttl_seconds: float = 600.0,
        *,
        bootstrap_token: str | None = None,
        session_token: str | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self._clock = clock
        self._created_at = self._clock()
        self.bootstrap_token = bootstrap_token or secrets.token_urlsafe(24)
        self.session_token = session_token or secrets.token_urlsafe(24)
        self._consumed = False

    def is_expired(self) -> bool:
        return (self._clock() - self._created_at) >= self.ttl_seconds

    def consume_bootstrap(self, token: str | None) -> str | None:
        """Validate and consume the one-time bootstrap token, returning the session token."""
        if not isinstance(token, str) or not token:
            return None
        matches = hmac.compare_digest(token, self.bootstrap_token)
        if self._consumed or self.is_expired() or not matches:
            return None
        self._consumed = True
        return self.session_token

    def is_authorized(self, cookie_header: str | None) -> bool:
        """Return True iff the Cookie header contains a valid mirros_session token."""
        if not isinstance(cookie_header, str) or not cookie_header:
            return False
        matched = False
        for part in cookie_header.split(";"):
            name, sep, value = part.strip().partition("=")
            if not sep or name.strip() != COOKIE_NAME:
                continue
            if hmac.compare_digest(value.strip(), self.session_token):
                matched = True
        return matched


def build_bootstrap_location(query: Mapping[str, Sequence[str]] | None) -> str:
    """Build a safe redirect location preserving only whitelisted query params."""
    query = query or {}
    raw_mode = query.get("mode", ["phone"])[0] if query.get("mode") else "phone"
    params: list[tuple[str, str]] = [("mode", "studio" if raw_mode == "studio" else "phone")]

    raw_software = query.get("software", [None])[0] if query.get("software") else None
    if raw_software == "1":
        params.append(("software", "1"))

    raw_quality = query.get("quality", [None])[0] if query.get("quality") else None
    if raw_quality in _SAFE_QUALITIES:
        params.append(("quality", raw_quality))

    raw_lang = query.get("lang", [None])[0] if query.get("lang") else None
    if raw_lang in _SAFE_LANGS:
        params.append(("lang", raw_lang))

    return "/?" + urlencode(params)
