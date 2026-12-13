from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest import mock

import pytest
from django.test import RequestFactory, override_settings

from renten.shared.clock import FixedClock
from renten.shared.ratelimit import Limit, check, client_ip

LIMIT = Limit("test", count=2, seconds=60)
START = datetime(2026, 12, 12, 10, 0, 10, tzinfo=UTC)


def test_allows_up_to_the_count_then_refuses_until_the_window_ends() -> None:
    clock = FixedClock(START)

    assert check(LIMIT, "203.0.113.5", clock).allowed
    assert check(LIMIT, "203.0.113.5", clock).allowed
    refused = check(LIMIT, "203.0.113.5", clock)

    assert not refused.allowed
    assert refused.retry_after == 50
    clock.set(START + timedelta(seconds=50))
    assert check(LIMIT, "203.0.113.5", clock).allowed


def test_counts_each_client_and_limit_separately() -> None:
    clock = FixedClock(START)
    for _ in range(2):
        check(LIMIT, "203.0.113.5", clock)

    assert check(LIMIT, "203.0.113.6", clock).allowed
    assert check(Limit("other", 2, 60), "203.0.113.5", clock).allowed


def test_allows_the_request_when_the_cache_fails() -> None:
    with mock.patch("renten.shared.ratelimit.cache.add", side_effect=OSError):
        assert check(LIMIT, "203.0.113.5", FixedClock(START)).allowed


@pytest.mark.parametrize(
    ("hops", "forwarded", "expected"),
    [
        (0, "198.51.100.1", "10.0.0.2"),  # no proxy: the header is ignored
        (1, "198.51.100.1, 203.0.113.9", "203.0.113.9"),  # Caddy appended
        (1, "", "10.0.0.2"),  # proxy sent no header
        (2, "198.51.100.1, 203.0.113.9, 10.0.0.7", "203.0.113.9"),
        (1, "not-an-ip", "unknown"),
    ],
)
def test_client_ip_trusts_only_the_proxies_it_is_told_about(
    hops: int, forwarded: str, expected: str
) -> None:
    request = RequestFactory().get(
        "/", REMOTE_ADDR="10.0.0.2", HTTP_X_FORWARDED_FOR=forwarded
    )

    with override_settings(RENTEN_PROXY_HOPS=hops):
        assert client_ip(request) == expected
