"""The tenant API boundary: no panel request is served without a verified JWT.

These started as regression tests for a live hole: with AUTH_V2 off (the
default), the middleware let an unauthenticated caller resolve the tenant from
`?merchant_slug=` / `X-Merchant-Slug` / `X-Merchant-Id`, so anyone on the
internet could rename a company, deactivate its store or write into its
catalog. The public storefront and password recovery must keep working
without a token, so both are pinned here too.
"""

import pytest
from rest_framework.test import APIClient

from apps.catalog.tests.factories import MerchantFactory
from apps.tenancy.tests.factories import EmployeeFactory, PlatformUserFactory

pytestmark = pytest.mark.django_db


def _tenant_client(profile):
    client = APIClient()
    login = client.post(
        "/api/auth/token/",
        {"username": profile.user.username, "password": "Pass123!"},
        format="json",
    )
    assert login.status_code == 200, login.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    return client


class TestUnauthenticatedTenantAccess:
    """S1: nothing reaches a panel view without a verified JWT."""

    def test_patch_merchant_without_token_is_rejected(self):
        merchant = MerchantFactory(slug="victim-rename", name="Victim Store")
        response = APIClient().patch(
            "/api/v1/merchant/?merchant_slug=victim-rename",
            {"name": "HACKED"},
            format="json",
        )
        assert response.status_code == 401
        merchant.refresh_from_db()
        assert merchant.name == "Victim Store"

    def test_deactivate_merchant_without_token_is_rejected(self):
        merchant = MerchantFactory(slug="victim-off", name="Victim Two")
        response = APIClient().patch(
            "/api/v1/merchant/?merchant_slug=victim-off",
            {"is_active": False},
            format="json",
        )
        assert response.status_code == 401
        merchant.refresh_from_db()
        assert merchant.is_active is True

    def test_catalog_write_without_token_is_rejected(self):
        merchant = MerchantFactory(slug="victim-catalog")
        response = APIClient().post(
            "/api/v1/categories/?merchant_slug=victim-catalog",
            {"name": "Injected"},
            format="json",
        )
        assert response.status_code == 401
        assert merchant.categories.count() == 0

    def test_header_tenant_id_without_token_is_rejected(self):
        merchant = MerchantFactory(slug="victim-header")
        response = APIClient().get(
            "/api/v1/employees/", HTTP_X_MERCHANT_ID=str(merchant.pk)
        )
        assert response.status_code == 401

    def test_master_api_without_token_is_rejected(self):
        response = APIClient().get("/api/master/companies/")
        assert response.status_code == 401


class TestPublicEndpointsRemainOpen:
    """S2 and S3: the storefront and password recovery never need a token."""

    def test_public_merchant_capability_is_public(self):
        MerchantFactory(slug="open-shop")
        response = APIClient().get("/api/v1/merchant/public/", {"slug": "open-shop"})
        assert response.status_code == 200
        assert response.data["slug"] == "open-shop"
        assert "mp_access_token" not in response.data

    def test_public_catalog_is_public(self):
        MerchantFactory(slug="open-catalog")
        response = APIClient().get("/api/public/open-catalog/catalog")
        assert response.status_code == 200

    def test_forgot_password_is_public(self):
        profile = PlatformUserFactory()
        response = APIClient().post(
            "/api/v1/users/forgot-password/",
            {"username": profile.user.username},
            format="json",
        )
        assert response.status_code == 200


class TestTokenBoundTenant:
    """S4: a token only ever acts on the merchant it was issued for."""

    def test_slug_cannot_redirect_a_write_to_another_merchant(self):
        alpha = PlatformUserFactory(
            role="ADMIN", merchant=MerchantFactory(slug="alpha", name="Alpha")
        )
        beta = PlatformUserFactory(
            role="ADMIN", merchant=MerchantFactory(slug="beta", name="Beta")
        )
        client = _tenant_client(alpha)

        response = client.patch(
            "/api/v1/merchant/?merchant_slug=beta", {"name": "HACKED"}, format="json"
        )

        beta.merchant.refresh_from_db()
        alpha.merchant.refresh_from_db()
        assert response.status_code == 200
        assert response.data["slug"] == "alpha"
        assert alpha.merchant.name == "HACKED"
        assert beta.merchant.name == "Beta"

    def test_header_tenant_id_cannot_redirect_a_read(self):
        alpha = PlatformUserFactory(role="ADMIN")
        beta = PlatformUserFactory(role="ADMIN")
        EmployeeFactory(merchant=alpha.merchant, cuil="20444444444")
        EmployeeFactory(merchant=beta.merchant, cuil="20555555555")
        client = _tenant_client(alpha)

        response = client.get(
            "/api/v1/employees/", HTTP_X_MERCHANT_ID=str(beta.merchant.pk)
        )

        assert response.status_code == 200
        assert {row["merchant_id"] for row in response.data} == {alpha.merchant_id}
