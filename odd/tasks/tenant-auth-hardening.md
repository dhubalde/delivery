# Tenant authorization hardening

Feature branch: `feat/catalogs-per-company-pr1-foundation`
Delivery strategy: `ask-on-risk` (default)
Test runner: `pytest apps -q` (backend)

## Specs

S1 — Every request to a tenant API path (`/api/v1/`, `/api/catalog/`, `/api/master/`) without a verified JWT is rejected with `401` **before** any read or write reaches a view.

S2 — The public storefront keeps working without a token: `/api/public/<slug>/...` and `/api/v1/merchant/public/?slug=<slug>` still answer `200`. The anonymous checkout reads `has_online_payments` from the second one.

S3 — Password recovery stays public: `POST /api/v1/users/forgot-password/` and `POST /api/v1/users/reset-confirm/` still work without a token, because the login screen calls them.

S4 — A valid tenant token acts only on its own merchant. Passing another merchant's `merchant_slug`, `X-Merchant-Slug`, `merchant_id` or `X-Merchant-Id` changes nothing.

S5 — A master/platform token is still rejected on tenant endpoints with `403`.

S6 — An invalid or expired `Bearer` is still rejected with `401` and never downgraded to header-based tenant resolution.

S7 — Panel tenant resolution never reads a client-supplied merchant identifier. The tenant comes only from `request.tenant_merchant_id`, which the middleware sets from the verified token.

## Tasks

- T1 [S1,S2,S3,S4,S5,S7] Write the regression tests first and observe RED — route: inline. Done: `backend/apps/common/tests/test_tenant_auth_boundary.py`, measured RED 5 failed / 5 passed, then 4 failed after fixing an incomplete fixture.
- T2 [S1,S2,S3,S5,S6] Middleware requires a verified JWT on tenant paths, with an explicit allowlist for the storefront capability and password recovery — route: inline. Done.
- T3 [S7] Panel helpers take the tenant only from the token (tenancy, catalog, orders, delivery, closing, notifications) — route: inline. Done: single source `backend/apps/common/tenancy.py`.
- T4 [S1..S7] Migrate the legacy header-flow tests to authenticated clients — route: inline. Done: `apps/tenancy/tests/helpers.py::tenant_client`.
- T5 Full backend suite green, frontend suite untouched, commit — route: inline. Done: pytest `apps -q` 353 passed; vitest 76 passed; `npm run build` OK; commit `195f247` (20 files, 299 insertions / 217 deletions) on top of `2609ccd`.

## Log

L1 — User's original request, verbatim: "que mas le podemos arreglar a la web?" and, on the audit findings, "si dale" approving the authorization fix first.

L2 — Audit finding (2026-11-26): a throwaway pytest probe proved that `PATCH /api/v1/merchant/?merchant_slug=victim {"name":"HACKED"}` returned `200` and renamed the company, `{"is_active": false}` turned the store off, and `POST /api/v1/categories/?merchant_slug=victim3` returned `201`, all unauthenticated. Root cause: `AUTH_V2` defaults to off in `config/settings.py:128`, `apps/common/middleware.py:125` only enforces the JWT when that flag is on, ~35 panel views declare `AllowAny`, and the panel helpers accept `merchant_slug` / `X-Merchant-Slug` / `merchant_id` / `X-Merchant-Id` from the caller.

L3 — Affected legacy tests identified: `test_auth.py` (2 tests encode the bypass as expected behaviour), `test_printing.py` (4), `test_online_payments.py` (2), `test_categories_api.py` (2), `test_public_order_manual_source.py` (1 helper), `test_cross_cutting.py` (1), `test_merchant_payment_config.py` (1).

L4 — Design constraint: there is no `REST_FRAMEWORK` settings block, so DRF defaults to `SessionAuthentication` / `BasicAuthentication` and `AllowAny`. A Bearer JWT is therefore invisible to DRF permissions and only the custom `TenantContextMiddleware` understands it. The enforcement has to live in the middleware; adding `IsAuthenticated` to the views alone would reject every real panel request.

L5 — Implementation (commit `195f247`, base `2609ccd`). Middleware now returns 401 on every tenant path without a verified JWT, unconditionally; allowlist is `/api/public/`, `/api/auth/`, `/admin/`, `/api/v1/merchant/public`, `/api/v1/users/forgot-password`, `/api/v1/users/reset-confirm`. The `AUTH_V2` setting was retired. All six duplicated helpers now delegate to `resolve_tenant_merchant_id` / `require_tenant_merchant_id` in `apps/common/tenancy.py`, which read only `request.tenant_merchant_id`. Legacy tests migrated to `tenant_client`, or inverted to assert 401.

L6 — Out of scope, still open (pre-existing): `DEBUG` defaults to on (`DJANGO_DEBUG` default `"1"`), and `PublicMerchantView` does not filter `is_active` even though the other public views do. Not touched by this change; recorded as follow-ups.
