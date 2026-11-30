"""Registered customers keep city/postal_code so checkout can prefill the map."""
import pytest
from rest_framework.test import APIClient

from apps.catalog.tests.factories import MerchantFactory
from apps.customers.models import Customer

pytestmark = pytest.mark.django_db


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


def test_register_persists_city_and_postal_code():
    merchant = MerchantFactory(slug="citycust", is_active=True)

    response = _register(APIClient(), merchant.slug, city="Rosario", postal_code="2000")

    assert response.status_code == 201, response.content
    body = response.json()["customer"]
    assert body["city"] == "Rosario"
    assert body["postal_code"] == "2000"
    customer = Customer.objects.get(pk=body["id"])
    assert customer.city == "Rosario"
    assert customer.postal_code == "2000"
