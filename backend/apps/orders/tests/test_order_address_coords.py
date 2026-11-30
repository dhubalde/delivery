"""The public order keeps the exact map point the customer confirmed at checkout."""
from datetime import time

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.tests.factories import CategoryFactory, MerchantFactory, ProductFactory
from apps.orders.models import Order
from apps.tenancy.models import Schedule, TimeRange
from apps.tenancy.tests.helpers import tenant_client

pytestmark = pytest.mark.django_db

LAT = -32.9468
LNG = -60.6393


def _open_merchant(slug):
    merchant = MerchantFactory(slug=slug, is_active=True)
    weekday = timezone.localdate().weekday()
    schedule, _ = Schedule.objects.get_or_create(merchant=merchant, weekday=weekday)
    TimeRange.objects.get_or_create(
        schedule=schedule, opens_at=time(0, 0), closes_at=time(23, 59, 59)
    )
    return merchant


def _make_product(merchant):
    category = CategoryFactory(merchant=merchant, is_active=True)
    return ProductFactory(
        merchant=merchant,
        category=category,
        name="Pote 1kg",
        price="100.00",
        product_type="UNIT",
        pote_size=None,
        min_flavors=None,
        max_flavors=None,
        is_active=True,
    )


def test_public_order_persists_coordinates():
    merchant = _open_merchant("coordorder")
    product = _make_product(merchant)

    response = APIClient().post(
        f"/api/public/{merchant.slug}/orders",
        data={
            "customer_name": "Guest",
            "customer_phone": "555-0000",
            "fulfillment": "DELIVERY",
            "address": "San Martín 1234",
            "city": "Rosario",
            "postal_code": "2000",
            "address_lat": LAT,
            "address_lng": LNG,
            "items": [{"product_id": product.pk, "quantity": 1}],
            "payments": [{"method": "EFECTIVO", "amount": "100.00"}],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="coord-1",
    )

    assert response.status_code == 201, response.content
    order = Order.objects.get(pk=response.json()["id"])
    assert order.address_lat == pytest.approx(LAT)
    assert order.address_lng == pytest.approx(LNG)

    # The board serializer is what the operator sees: it must expose the point.
    board = tenant_client(merchant).get("/api/v1/orders")
    assert board.status_code == 200
    entry = next(o for o in board.json() if o["id"] == order.pk)
    assert entry["address_lat"] == pytest.approx(LAT)
    assert entry["address_lng"] == pytest.approx(LNG)


def test_coordinates_are_optional():
    """Orders without a map point (manual entry, pickup) still work."""
    merchant = _open_merchant("coordpickup")
    product = _make_product(merchant)

    response = APIClient().post(
        f"/api/public/{merchant.slug}/orders",
        data={
            "customer_name": "Guest",
            "customer_phone": "555-0001",
            "fulfillment": "PICKUP",
            "items": [{"product_id": product.pk, "quantity": 1}],
            "payments": [{"method": "EFECTIVO", "amount": "100.00"}],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="coord-2",
    )

    assert response.status_code == 201, response.content
    order = Order.objects.get(pk=response.json()["id"])
    assert order.address_lat is None
    assert order.address_lng is None
