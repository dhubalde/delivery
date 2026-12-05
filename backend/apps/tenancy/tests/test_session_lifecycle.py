"""Session lifecycle: revocation must kill the refresh token, not just the
access token.

Regression guard for a real gap: ``SessionRecord`` stored only the access
``jti``, so a revoked session could still mint fresh access tokens through
``/api/auth/token/refresh/`` (whose new ``jti`` was never recorded and never
revoked). These tests pin the fixed behavior.
"""

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.tenancy.models import SessionRecord
from apps.tenancy.tests.factories import PlatformUserFactory

pytestmark = pytest.mark.django_db

LOGIN = "/api/auth/token/"
REFRESH = "/api/auth/token/refresh/"
LOGOUT = "/api/v1/users/logout/"
MASTER_LOGOUT = "/api/master/logout/"


def _login_name(username, password="Pass123!"):
    resp = APIClient().post(
        LOGIN, {"username": username, "password": password}, format="json"
    )
    assert resp.status_code == 200, resp.data
    return resp.data["access"], resp.data["refresh"]


def _login(profile):
    return _login_name(profile.user.username)


def _refresh(refresh):
    return APIClient().post(REFRESH, {"refresh": refresh}, format="json")


def _authed(access):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


def test_refresh_works_while_session_is_active():
    """S5: the normal flow keeps working and the new access is usable."""
    user = PlatformUserFactory(role="ADMIN")
    _access, refresh = _login(user)

    resp = _refresh(refresh)

    assert resp.status_code == 200, resp.data
    assert resp.data.get("access")
    assert _authed(resp.data["access"]).get("/api/v1/employees/").status_code == 200


def test_refresh_rotation_invalidates_the_previous_refresh():
    """S3: the old refresh jti cannot be replayed after rotation."""
    user = PlatformUserFactory(role="ADMIN")
    _access, refresh = _login(user)

    first = _refresh(refresh)
    assert first.status_code == 200, first.data
    rotated = first.data["refresh"]

    replay = _refresh(refresh)
    assert replay.status_code == 401

    again = _refresh(rotated)
    assert again.status_code == 200, again.data


def test_revoked_session_cannot_refresh():
    """S1/S2: a revoked session's refresh is rejected."""
    user = PlatformUserFactory(role="ADMIN")
    _access, refresh = _login(user)
    SessionRecord.objects.filter(user=user.user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )

    resp = _refresh(refresh)

    assert resp.status_code == 401


def test_admin_revoke_endpoint_kills_the_refresh():
    """S1: the real admin 'revoke sessions' endpoint invalidates the refresh."""
    admin = PlatformUserFactory(role="ADMIN")
    target = PlatformUserFactory(role="CAJERO", merchant=admin.merchant)
    _target_access, target_refresh = _login(target)
    admin_access, _ = _login(admin)

    revoke = _authed(admin_access).post(
        f"/api/v1/users/{target.user.pk}/sessions/revoke/", {}, format="json"
    )
    assert revoke.status_code == 200, revoke.data
    assert revoke.data["revoked"] >= 1

    assert _refresh(target_refresh).status_code == 401


def test_logout_revokes_access_and_refresh():
    """S4: server-side logout revokes the current session."""
    user = PlatformUserFactory(role="ADMIN")
    access, refresh = _login(user)
    client = _authed(access)

    out = client.post(LOGOUT, {}, format="json")
    assert out.status_code == 200, out.data
    assert out.data["revoked"] == 1

    assert _refresh(refresh).status_code == 401
    assert client.get("/api/v1/employees/").status_code == 401


def test_refresh_does_not_multiply_sessions():
    """S3: refreshing keeps the same session row (cap counts logins, not refreshes)."""
    user = PlatformUserFactory(role="CAJERO")  # OPERATIVE cap = 2
    _access, refresh = _login(user)
    for _ in range(3):
        resp = _refresh(refresh)
        assert resp.status_code == 200, resp.data
        refresh = resp.data["refresh"]

    assert SessionRecord.objects.filter(
        user=user.user, revoked_at__isnull=True
    ).count() == 1


def test_master_logout_revokes_the_master_session():
    """S4: a master session (merchant_id null) revokes via /master/logout/.

    Regression: a master token is 403 on /api/v1/, so /api/v1/users/logout/ is
    unreachable for masters and their 7-day refresh survived logout.
    """
    from django.contrib.auth.models import User

    User.objects.create_superuser("master1", password="Pass123!")
    access, refresh = _login_name("master1")
    client = _authed(access)

    out = client.post(MASTER_LOGOUT, {}, format="json")
    assert out.status_code == 200, out.data
    assert out.data["revoked"] == 1

    assert _refresh(refresh).status_code == 401
    # A revoked master token is rejected on a master route (401, not 403).
    assert client.get("/api/master/sessions/").status_code == 401


def test_master_revoke_endpoint_kills_the_refresh():
    """S1: the master 'revoke sessions' endpoint invalidates the refresh."""
    from django.contrib.auth.models import User

    User.objects.create_superuser("master2", password="Pass123!")
    target = PlatformUserFactory(role="CAJERO")
    _taccess, target_refresh = _login(target)
    master_access, _ = _login_name("master2")

    resp = _authed(master_access).post(
        "/api/master/sessions/revoke/", {"username": target.user.username}, format="json"
    )
    assert resp.status_code == 200, resp.data
    assert resp.data["revoked"] >= 1

    assert _refresh(target_refresh).status_code == 401


def test_session_cap_eviction_kills_the_oldest_refresh():
    """S1: a login that evicts the oldest session also kills that refresh."""
    user = PlatformUserFactory(role="CAJERO")  # OPERATIVE cap = 2
    _a1, r1 = _login(user)
    _a2, r2 = _login(user)
    _a3, r3 = _login(user)

    assert _refresh(r1).status_code == 401
    assert _refresh(r2).status_code == 200
    assert _refresh(r3).status_code == 200


def test_password_reset_request_kills_the_refresh():
    """S1: an admin password reset request invalidates the target's refresh."""
    admin = PlatformUserFactory(role="ADMIN")
    target = PlatformUserFactory(role="CAJERO", merchant=admin.merchant)
    _taccess, target_refresh = _login(target)
    admin_access, _ = _login(admin)

    resp = _authed(admin_access).post(
        "/api/v1/users/reset-request/", {"username": target.user.username}, format="json"
    )
    assert resp.status_code == 200, resp.data
    assert _refresh(target_refresh).status_code == 401
