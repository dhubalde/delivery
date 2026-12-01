"""The DRF layer is deny-by-default.

A view that forgets ``permission_classes`` must still require a verified JWT,
and public endpoints must stay explicitly open.
"""
from types import SimpleNamespace

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.catalog.tests.factories import MerchantFactory
from apps.catalog.views import CatalogStatView
from apps.common.permissions import IsAuthenticatedByMiddleware
from apps.tenancy.tests.helpers import tenant_client


def test_default_permission_classes_are_wired():
    defaults = settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]
    assert defaults == ["apps.common.permissions.IsAuthenticatedByMiddleware"]


def test_permission_denies_without_a_verified_token():
    request = SimpleNamespace()  # the middleware did not mark this request
    assert IsAuthenticatedByMiddleware().has_permission(request, None) is False


def test_permission_allows_a_verified_token():
    request = SimpleNamespace(auth_verified=True)
    assert IsAuthenticatedByMiddleware().has_permission(request, None) is True


def test_view_without_permission_classes_uses_the_default():
    """CatalogStatView declares no permissions: it must inherit the default."""
    names = [type(p).__name__ for p in CatalogStatView().get_permissions()]
    assert names == ["IsAuthenticatedByMiddleware"]


@pytest.mark.django_db
def test_view_without_permission_classes_still_requires_auth():
    merchant = MerchantFactory(slug="permdefault", is_active=True)

    anonymous = APIClient().get("/api/catalog/stat/")
    assert anonymous.status_code == 401

    authenticated = tenant_client(merchant).get("/api/catalog/stat/")
    assert authenticated.status_code == 200
