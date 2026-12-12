"""Per-client request limits for public pages (system design: rate limit on
the availability API, login and OTP, by IP).

Counts live in Django's ``default`` cache: Redis in production, so every
web process shares them; local memory in development and tests. A fixed
window is enough here: the goal is to stop floods and fake holds, not to
meter usage exactly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from ipaddress import ip_address

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest

from .clock import Clock

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Limit:
    """At most ``count`` requests per ``seconds`` from one client."""

    name: str
    count: int
    seconds: int


@dataclass(frozen=True, slots=True)
class Verdict:
    allowed: bool
    retry_after: int  # seconds until the window ends; 0 when allowed


def check(limit: Limit, client: str, clock: Clock) -> Verdict:
    """Count one request from ``client`` against ``limit``.

    If the cache cannot be reached the request is allowed and the failure
    logged: an outage of the counter store must not take the booking site
    down with it.
    """
    now = int(clock.now().timestamp())
    window = now // limit.seconds
    key = f"rl:{limit.name}:{client}:{window}"
    try:
        # add() only sets a missing key, so the first request of a window
        # starts the count and the key expires with the window.
        if cache.add(key, 1, timeout=limit.seconds + 1):
            used = 1
        else:
            used = cache.incr(key)
    except Exception:  # noqa: BLE001 - any cache failure fails open
        log.exception("rate limit cache unavailable; allowing request")
        return Verdict(allowed=True, retry_after=0)
    if used > limit.count:
        return Verdict(allowed=False, retry_after=(window + 1) * limit.seconds - now)
    return Verdict(allowed=True, retry_after=0)


def client_ip(request: HttpRequest) -> str:
    """The visitor's IP address.

    Behind ``RENTEN_PROXY_HOPS`` trusted proxies (Caddy in production), the
    address is that many entries from the right of ``X-Forwarded-For``;
    entries further left are written by the client and cannot be trusted.
    With no proxies, ``REMOTE_ADDR`` is used.
    """
    hops: int = settings.RENTEN_PROXY_HOPS
    remote = request.META.get("REMOTE_ADDR", "")
    if hops > 0:
        forwarded = [
            part.strip()
            for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")
            if part.strip()
        ]
        if len(forwarded) >= hops:
            remote = forwarded[-hops]
    try:
        return str(ip_address(remote))
    except ValueError:
        return "unknown"
