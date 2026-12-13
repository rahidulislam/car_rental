"""Fixtures for every test in the project."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _empty_cache() -> Iterator[None]:
    """Each test starts with no rate-limit counts left by another."""
    cache.clear()
    yield
    cache.clear()
