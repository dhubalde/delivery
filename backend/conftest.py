import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache_between_tests():
    """DRF throttles keep their counters in the cache.

    Reset them per test so a test that logs in many times (for example the
    tenant test client) never leaks HTTP 429 into an unrelated test.
    """
    cache.clear()
    yield
    cache.clear()
