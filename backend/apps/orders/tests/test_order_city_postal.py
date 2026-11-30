"""City and postal code must persist on a public order (map precision)."""
from datetime import time

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.tests.factories import CategoryFactory, MerchantFactory, ProductFactory
from apps.orders.models import Order
from apps.tenancy.models import Schedule, TimeRange

pytestmark = pytest.mark.django_db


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


def test_public_order_persists_city_and_postal_code():
    merchant = _open_merchant("cityorder")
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
            "items": [{"product_id": product.pk, "quantity": 1}],
            "payments": [{"method": "EFECTIVO", "amount": "100.00"}],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="city-1",
    )

    assert response.status_code == 201, response.content
    order = Order.objects.get(pk=response.json()["id"])
    assert order.city == "Rosario"
    assert order.postal_code == "2000"
