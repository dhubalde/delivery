"""Registered customers keep the exact map point (lat/lng) of their default address."""
import pytest
from rest_framework.test import APIClient

from apps.catalog.tests.factories import MerchantFactory
from apps.customers.models import Customer

pytestmark = pytest.mark.django_db

LAT = -32.9468
LNG = -60.6393


def _register(client, slug, **extra):
    payload = {
        "email": "ana@example.com",
        "phone": "+543425551234",
        "name": "Ana",
        "default_address": "San Martín 1234",
        "password": "Pass123!",
    }
    payload.update(extra)
    return client.post(f"/api/public/{slug}/customers/register", payload, format="json")


def test_register_persists_coordinates():
    merchant = MerchantFactory(slug="coordcust", is_active=True)

    response = _register(APIClient(), merchant.slug, address_lat=LAT, address_lng=LNG)

    assert response.status_code == 201, response.content
    body = response.json()["customer"]
    assert body["address_lat"] == pytest.approx(LAT)
    assert body["address_lng"] == pytest.approx(LNG)
    customer = Customer.objects.get(pk=body["id"])
    assert customer.address_lat == pytest.approx(LAT)
    assert customer.address_lng == pytest.approx(LNG)


def test_me_patch_updates_coordinates():
    merchant = MerchantFactory(slug="coordme", is_active=True)
    token = _register(APIClient(), merchant.slug).json()["access"]

    response = APIClient().patch(
        f"/api/public/{merchant.slug}/customers/me",
        {"address_lat": LAT, "address_lng": LNG},
        format="json",
        HTTP_AUTHORIZATION=f"Customer {token}",
    )

    assert response.status_code == 200, response.content
    body = response.json()
    assert body["address_lat"] == pytest.approx(LAT)
    assert body["address_lng"] == pytest.approx(LNG)
    customer = Customer.objects.get(pk=body["id"])
    assert customer.address_lat == pytest.approx(LAT)
    assert customer.address_lng == pytest.approx(LNG)


def test_coordinates_are_optional():
    """Existing flows (no map point) keep working: both stay null."""
    merchant = MerchantFactory(slug="coordnull", is_active=True)

    response = _register(APIClient(), merchant.slug)

    assert response.status_code == 201, response.content
    body = response.json()["customer"]
    assert body["address_lat"] is None
    assert body["address_lng"] is None
