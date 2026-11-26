"""Shared helpers for the tenant API tests."""

from rest_framework.test import APIClient

from apps.tenancy.tests.factories import PlatformUserFactory


def tenant_client(merchant, role="ADMIN"):
    """An APIClient authenticated as a user of ``merchant``.

    Panel endpoints take the tenant from the verified JWT. A merchant slug or
    id sent by the client is ignored on purpose, so tests that need to act on a
    company must authenticate as one of its users.
    """
    profile = PlatformUserFactory(merchant=merchant, role=role)
    client = APIClient()
    login = client.post(
        "/api/auth/token/",
        {"username": profile.user.username, "password": "Pass123!"},
        format="json",
    )
    assert login.status_code == 200, login.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    return client
