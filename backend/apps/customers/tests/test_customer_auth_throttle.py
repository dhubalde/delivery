"""Customer login and register are brute-force throttled per client IP."""
import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.catalog.tests.factories import MerchantFactory

pytestmark = pytest.mark.django_db


def _limit(scope: str) -> int:
    rate = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope]
    return int(rate.split("/")[0])


def test_customer_login_is_throttled():
    merchant = MerchantFactory(slug="thrlogin", is_active=True)
    client = APIClient()
    limit = _limit("auth-login")

    statuses = [
        client.post(
            f"/api/public/{merchant.slug}/customers/login",
            {"email": "nobody@example.com", "password": "wrong"},
            format="json",
        ).status_code
        for _ in range(limit + 1)
    ]

    assert 429 not in statuses[:-1]
    assert statuses[-1] == 429


def test_customer_register_is_throttled():
    merchant = MerchantFactory(slug="thrreg", is_active=True)
    client = APIClient()
    limit = _limit("auth-register")

    statuses = [
        client.post(
            f"/api/public/{merchant.slug}/customers/register",
            {"email": "x@example.com"},  # invalid payload still counts
            format="json",
        ).status_code
        for _ in range(limit + 1)
    ]

    assert statuses[-1] == 429
