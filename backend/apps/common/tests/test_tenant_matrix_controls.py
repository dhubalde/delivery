"""Positive controls and invariant probes for the cross-tenant matrix.

Complements ``test_tenant_matrix.py``: proves a merchant A ADMIN can still
read its own objects (so a cross-tenant 404 is not a blanket 404), that the
payment endpoints answer 403 TENANT_MISMATCH for another tenant, and that a
refused payment link leaves the victim's payment set untouched.
"""

import datetime

import pytest

from apps.catalog.tests.factories import (
    CategoryFactory,
    FlavorFactory,
    MerchantFactory,
    ProductFactory,
)
from apps.delivery.tests.factories import ZoneFactory
from apps.notifications.models import (
    Notification,
    NotificationRecipientType,
    NotificationType,
)
from apps.orders.models import Order
from apps.orders.tests.factories import OrderFactory
from apps.payments.models import Payment
from apps.payments.tests.factories import PaymentFactory
from apps.tenancy.models import SpecialDate
from apps.tenancy.tests.factories import (
    BranchFactory,
    EmployeeFactory,
    PlatformUserFactory,
)
from apps.tenancy.tests.helpers import tenant_client

pytestmark = pytest.mark.django_db


def _pair():
    a = MerchantFactory(slug="controls-a", name="Controls A", is_active=True)
    a.has_branches = True
    a.save(update_fields=["has_branches"])
    b = MerchantFactory(slug="controls-b", name="Controls B", is_active=True)
    return a, b


def test_same_tenant_admin_reads_its_own_objects():
    """S1 positive control: a 404 is tenant scoping, not a dead route."""
    a, _ = _pair()
    client = tenant_client(a, role="ADMIN")
    cat = CategoryFactory(merchant=a)
    prod = ProductFactory(merchant=a, category=cat)
    flav = FlavorFactory(merchant=a)
    zone = ZoneFactory(merchant=a)
    order = OrderFactory(merchant=a)
    special = SpecialDate.objects.create(merchant=a, date=datetime.date(2026, 2, 2))
    employee = EmployeeFactory(merchant=a)
    user = PlatformUserFactory(merchant=a)
    branch = BranchFactory(merchant=a)
    notif = Notification.objects.create(
        merchant=a,
        recipient_type=NotificationRecipientType.EMPLOYEE,
        message="x",
        type=NotificationType.SYSTEM,
    )
    for url in [
        f"/api/v1/categories/{cat.pk}/",
        f"/api/v1/products/{prod.pk}/",
        f"/api/v1/flavors/{flav.pk}/",
        f"/api/v1/zones/{zone.pk}/",
        f"/api/v1/orders/{order.pk}/",
        f"/api/v1/special-dates/{special.pk}/",
        f"/api/v1/employees/{employee.pk}/",
        f"/api/v1/users/{user.pk}/",
        f"/api/v1/branches/{branch.pk}/",
        f"/api/v1/users/{user.pk}/sessions/",
        f"/api/v1/notifications/{notif.pk}/",
    ]:
        resp = client.get(url)
        assert resp.status_code == 200, (url, resp.status_code, resp.content)


def test_cross_tenant_confirm_transfer_403_code_and_state():
    a, b = _pair()
    client = tenant_client(a, role="ADMIN")
    payment = PaymentFactory(
        order=OrderFactory(merchant=b, state=Order.State.RECIBIDO),
        method=Payment.Method.TRANSFER,
        status=Payment.Status.PENDING,
    )
    resp = client.post(f"/api/v1/payments/{payment.pk}/confirm-transfer", format="json")
    assert resp.status_code == 403, resp.content
    assert resp.data["error"]["code"] == "TENANT_MISMATCH"
    payment.refresh_from_db()
    assert payment.status == Payment.Status.PENDING


def test_cross_tenant_payment_link_refused_without_side_effects():
    a, b = _pair()
    client = tenant_client(a, role="ADMIN")
    order = OrderFactory(merchant=b, state=Order.State.RECIBIDO)
    resp = client.post(f"/api/v1/orders/{order.pk}/payment-link", format="json")
    assert resp.status_code == 403, resp.content
    assert resp.data["error"]["code"] == "TENANT_MISMATCH"
    assert order.payments.count() == 0


def test_same_merchant_payment_link_passes_the_tenant_gate():
    a, _ = _pair()
    client = tenant_client(a, role="ADMIN")
    order = OrderFactory(merchant=a, state=Order.State.RECIBIDO)
    resp = client.post(f"/api/v1/orders/{order.pk}/payment-link", format="json")
    assert resp.status_code == 409, resp.content
    assert resp.data["error"]["code"] == "MP_NOT_CONFIGURED"
