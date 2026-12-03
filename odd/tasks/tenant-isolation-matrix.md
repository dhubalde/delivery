# Cross-tenant isolation matrix (+ payment authorization fix)

Objective: prove at the API level that a merchant A token can never read or
write merchant B's resources, and close what the matrix finds.
Branch: `feat/catalogs-per-company-pr1-foundation`
Delivery: work-unit commit on the feature branch (push/PR stay a user decision)
Test runner: `pytest` from `backend/`, via `../.venv/Scripts/python.exe -m pytest`

## Specs

- **S1.** For every panel resource that takes an object id, a merchant A token
  requesting merchant B's object answers **403 or 404** (never 200):
  categories, products, flavors, zones, orders, special-dates, employees,
  users, branches, user-sessions, notifications.
- **S2.** Cross-tenant writes are refused **and** leave B's data unchanged:
  order transition, print-job printed, schedule delete, employee delete,
  category patch, transfer confirmation, order payment link.
- **S3.** The attacker in the matrix is the tenant's most privileged role
  (`ADMIN`): if ADMIN of A cannot cross, no lesser role of A can either.
  Platform staff (profile with `merchant=None`) remain cross-merchant by
  design and are out of scope.
- **S4.** Payment endpoints decide cross-merchant access by the tenant
  identity (`merchant_id`; `None` = platform master), not by the role string.
  A tenant `ADMIN` (role "ADMIN", merchant A) must not confirm or link
  merchant B's payment/order.

## Tasks

- **T1** (S1, S2, S3) matrix test file — done
- **T2** (S4) fix the payment authorization leak — done
- **T3** (S1–S4) matrix RED→GREEN + full suite — done; independent verifier
  **unavailable** (runtime free-usage limit), parent self-review performed

Risk: high (security item 2 — authorization/permissions; payment mutation).

## Log

- **L1** (user): "matriz" — build the multi-tenant test matrix proving a
  merchant A token against merchant B's resources returns 404/403.
- **L2** Matrix written (`backend/apps/common/tests/test_tenant_matrix.py`,
  18 cases). First run: **16 passed, 2 failed** — confirmed two real
  cross-tenant leaks for a *tenant* `ADMIN` of A:
  - `POST /api/v1/payments/<B>/confirm-transfer` → **200, B's payment set to
    CONFIRMED** (money-affecting write across tenants).
  - `POST /api/v1/orders/<B>/payment-link` → **409 MP_NOT_CONFIGURED**: the
    request passed the tenant check and reached the payment service with B's
    order (authorization bypass).
- **L3** Root cause: `apps/payments/views.py` used `profile.role != "ADMIN"`
  as a proxy for "platform master". But a platform master is
  `profile.is_platform` (`merchant_id is None`), and a tenant `ADMIN` also has
  `role == "ADMIN"` — so the check was skipped and cross-tenant access was
  allowed. Fix: gate on `not profile.is_platform and
  profile.merchant_id != order.merchant_id` in both views (403 TENANT_MISMATCH,
  consistent with the existing payment design). Same-merchant ADMIN and
  non-ADMIN flows unchanged; `test_transfer_confirm.py` still green.
- **L4** GREEN evidence: matrix **18 passed**; `apps/payments` **47 passed**;
  full suite **393 passed**, `manage.py check` clean.
- **L5** Independent verification could not run: the verifier subagent returned
  "Free usage limit reached" (a runtime/plan limit, not a code failure). No PASS
  was invented. Parent self-review: `OrderTransitionView` uses the same
  `role != "ADMIN"` string but its queryset is already tenant-filtered (404
  before the check, pinned by `test_order_transition_is_blocked`); the two
  payment views now gate on `not profile.is_platform and
  profile.merchant_id != order.merchant_id`; same-merchant ADMIN and
  non-ADMIN flows unchanged. Re-run an independent verifier when the limit
  resets.
