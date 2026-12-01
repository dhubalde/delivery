"""Platform login and password recovery are throttled per client IP."""
import pytest
from django.conf import settings
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


def _limit(scope: str) -> int:
    rate = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope]
    return int(rate.split("/")[0])


def test_platform_login_is_throttled():
    client = APIClient()
    limit = _limit("auth-login")

    statuses = [
        client.post(
            "/api/auth/token/", {"username": "ghost", "password": "x"}, format="json"
        ).status_code
        for _ in range(limit + 1)
    ]

    assert statuses[-1] == 429


def test_forgot_password_is_throttled():
    client = APIClient()
    limit = _limit("auth-password-reset")

    statuses = [
        client.post(
            "/api/v1/users/forgot-password/", {"username": "ghost"}, format="json"
        ).status_code
        for _ in range(limit + 1)
    ]

    assert statuses[-1] == 429


def test_reset_confirm_is_throttled():
    client = APIClient()
    limit = _limit("auth-password-reset")

    statuses = [
        client.post(
            "/api/v1/users/reset-confirm/",
            {"token": "bad", "password": "x"},
            format="json",
        ).status_code
        for _ in range(limit + 1)
    ]

    assert statuses[-1] == 429
