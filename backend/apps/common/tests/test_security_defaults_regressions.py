"""Durable regression probes for odd/tasks/security-api-defaults.md (S1, S3, S4).

The XFF cases guard against a client-supplied X-Forwarded-For resetting the
throttle bucket: the client is identified through the trusted proxy hop, not the
raw header.
"""
import re

import pytest
from django.conf import settings
from django.test import override_settings
from django.urls import path
from rest_framework.response import Response
from rest_framework.test import APIClient
from rest_framework.views import APIView

from apps.catalog.tests.factories import MerchantFactory
from apps.tenancy.auth import WorkZoneTokenView
from apps.tenancy.tests.helpers import tenant_client
from config.urls import urlpatterns as base_urlpatterns

pytestmark = pytest.mark.django_db


class _NoPermsView(APIView):  # deliberately omits permission_classes
    def get(self, request):
        return Response({"ok": True})


urlpatterns = list(base_urlpatterns) + [
    path("api/public/verify-no-perms/", _NoPermsView.as_view()),
]


def _limit(scope):
    return int(settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope].split("/")[0])


def _login(client, slug, **extra):
    return client.post(
        f"/api/public/{slug}/customers/login",
        {"email": "nobody@example.com", "password": "wrong"},
        format="json",
        **extra,
    )


@override_settings(ROOT_URLCONF=__name__)
def test_deny_by_default_blocks_a_public_path_view_without_perms():
    merchant = MerchantFactory(slug="permprobe", is_active=True)
    assert APIClient().get("/api/public/verify-no-perms/").status_code in (401, 403)
    assert tenant_client(merchant).get("/api/public/verify-no-perms/").status_code == 200


def test_platform_token_view_stays_open():
    assert WorkZoneTokenView().get_permissions() == []
    response = APIClient().post(
        "/api/auth/token/", {"username": "ghost", "password": "x"}, format="json"
    )
    assert response.status_code == 401
    assert b"Authentication required" not in response.content


def test_throttle_is_per_client_ip():
    merchant = MerchantFactory(slug="thrip", is_active=True)
    limit = _limit("auth-login")
    client = APIClient()

    first = [_login(client, merchant.slug, REMOTE_ADDR="198.18.0.1").status_code for _ in range(limit)]
    assert 429 not in first
    assert _login(client, merchant.slug, REMOTE_ADDR="198.18.0.1").status_code == 429
    assert _login(client, merchant.slug, REMOTE_ADDR="198.18.0.2").status_code != 429


def test_spoofed_xff_does_not_reset_the_login_limit():
    """A rotating client-supplied X-Forwarded-For must not grant fresh guesses."""
    merchant = MerchantFactory(slug="thrxff", is_active=True)
    limit = _limit("auth-login")
    client = APIClient()

    statuses = [
        _login(
            client,
            merchant.slug,
            REMOTE_ADDR="198.18.0.3",
            HTTP_X_FORWARDED_FOR=f"203.0.113.{i}, 198.18.0.3",
        ).status_code
        for i in range(limit + 1)
    ]

    assert statuses[-1] == 429, statuses


def test_throttle_rates_are_configured():
    rates = settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    pattern = r"\d+/(s|sec|second|m|min|minute|h|hour|d|day)"
    for scope in ("auth-login", "auth-register", "auth-password-reset"):
        assert re.fullmatch(pattern, rates[scope]), (scope, rates[scope])
