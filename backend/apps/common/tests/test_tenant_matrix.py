"""Cross-tenant access matrix.

Every panel resource that takes an object id must answer 403/404 when a
merchant A token asks for merchant B's object, and must never mutate it.

The attacker is A's most privileged *tenant* role (``ADMIN``): if ADMIN of A
cannot cross, no lesser role of A can either. Platform masters (profile with
``merchant=None``) are out of scope here — they are allowed cross-merchant by
design.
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
from apps.orders.models import Order, PrintJob
from apps.orders.tests.factories import OrderFactory
from apps.payments.models import Payment
from apps.payments.tests.factories import PaymentFactory
from apps.tenancy.models import Employee, Schedule, SpecialDate
from apps.tenancy.tests.factories import (
    BranchFactory,
    EmployeeFactory,
    PlatformUserFactory,
)
from apps.tenancy.tests.helpers import tenant_client

pytestmark = pytest.mark.django_db

# Secure outcome for a cross-tenant request: the object is invisible (404) or
# the request is explicitly refused (403). Anything else means it leaked or was
# served, even if it later failed for an unrelated reason.
CROSS = (403, 404)


def _pair():
    """Merchant A (attacker, ADMIN) and merchant B (victim)."""
    a = MerchantFactory(slug="matrix-a", name="Matrix A", is_active=True)
    b = MerchantFactory(slug="matrix-b", name="Matrix B", is_active=True)
    a.has_branches = True
    a.save(update_fields=["has_branches"])
    return a, b


def _admin(merchant):
    return tenant_client(merchant, role="ADMIN")


class TestReadCrossTenant:
    def test_category(self):
        a, b = _pair()
        obj = CategoryFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/categories/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_product(self):
        a, b = _pair()
        obj = ProductFactory(merchant=b, category=CategoryFactory(merchant=b))
        resp = _admin(a).get(f"/api/v1/products/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_flavor(self):
        a, b = _pair()
        obj = FlavorFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/flavors/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_zone(self):
        a, b = _pair()
        obj = ZoneFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/zones/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_order(self):
        a, b = _pair()
        obj = OrderFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/orders/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_special_date(self):
        a, b = _pair()
        obj = SpecialDate.objects.create(merchant=b, date=datetime.date(2026, 1, 1))
        resp = _admin(a).get(f"/api/v1/special-dates/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_employee(self):
        a, b = _pair()
        obj = EmployeeFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/employees/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_user(self):
        a, b = _pair()
        obj = PlatformUserFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/users/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_branch(self):
        a, b = _pair()
        obj = BranchFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/branches/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content

    def test_user_sessions(self):
        a, b = _pair()
        obj = PlatformUserFactory(merchant=b)
        resp = _admin(a).get(f"/api/v1/users/{obj.pk}/sessions/")
        assert resp.status_code in CROSS, resp.content

    def test_notification(self):
        a, b = _pair()
        obj = Notification.objects.create(
            merchant=b,
            recipient_type=NotificationRecipientType.EMPLOYEE,
            message="x",
            type=NotificationType.SYSTEM,
        )
        resp = _admin(a).get(f"/api/v1/notifications/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content


class TestWriteCrossTenant:
    def test_patch_category_is_blocked(self):
        a, b = _pair()
        obj = CategoryFactory(merchant=b, name="Original")
        resp = _admin(a).patch(
            f"/api/v1/categories/{obj.pk}/", {"name": "HACKED"}, format="json"
        )
        assert resp.status_code in CROSS, resp.content
        obj.refresh_from_db()
        assert obj.name == "Original"

    def test_delete_employee_is_blocked(self):
        a, b = _pair()
        obj = EmployeeFactory(merchant=b)
        resp = _admin(a).delete(f"/api/v1/employees/{obj.pk}/")
        assert resp.status_code in CROSS, resp.content
        assert Employee.all_objects.filter(pk=obj.pk).exists()

    def test_delete_schedule_is_blocked(self):
        a, b = _pair()
        sched = Schedule.objects.create(merchant=b, weekday=0)
        resp = _admin(a).delete(f"/api/v1/schedules/{sched.pk}/")
        assert resp.status_code in CROSS, resp.content
        assert Schedule.all_objects.filter(pk=sched.pk).exists()

    def test_order_transition_is_blocked(self):
        a, b = _pair()
        obj = OrderFactory(merchant=b, state=Order.State.RECIBIDO)
        resp = _admin(a).post(
            f"/api/v1/orders/{obj.pk}/transition/",
            {"to_state": Order.State.PREPARACION},
            format="json",
        )
        assert resp.status_code in CROSS, resp.content
        obj.refresh_from_db()
        assert obj.state == Order.State.RECIBIDO

    def test_print_job_printed_is_blocked(self):
        a, b = _pair()
        order = OrderFactory(merchant=b)
        job = PrintJob.objects.create(merchant=b, order=order)
        resp = _admin(a).post(f"/api/v1/print-jobs/{job.pk}/printed/", format="json")
        assert resp.status_code in CROSS, resp.content
        job.refresh_from_db()
        assert job.printed_at is None

    def test_confirm_transfer_is_blocked(self):
        a, b = _pair()
        order = OrderFactory(merchant=b, state=Order.State.RECIBIDO)
        pay = PaymentFactory(
            order=order,
            method=Payment.Method.TRANSFER,
            status=Payment.Status.PENDING,
        )
        resp = _admin(a).post(
            f"/api/v1/payments/{pay.pk}/confirm-transfer", format="json"
        )
        assert resp.status_code in CROSS, resp.content
        pay.refresh_from_db()
        assert pay.status == Payment.Status.PENDING

    def test_order_payment_link_is_blocked(self):
        a, b = _pair()
        order = OrderFactory(merchant=b, state=Order.State.RECIBIDO)
        resp = _admin(a).post(
            f"/api/v1/orders/{order.pk}/payment-link", format="json"
        )
        assert resp.status_code in CROSS, resp.content
