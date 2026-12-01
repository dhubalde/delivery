# Security: deny-by-default API + auth throttling

Objective: close the two structural API gaps — DRF views without an explicit
`permission_classes` are no longer public by accident, and brute-forceable auth
endpoints are rate limited.
Branch: `feat/catalogs-per-company-pr1-foundation`
Delivery: work-unit commit on the feature branch (push/PR stay a user decision)
Test runner: `pytest` from `backend/`, via `../.venv/Scripts/python.exe -m pytest`

## Specs

- **S1.** `REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"]` is
  `["apps.common.permissions.IsAuthenticatedByMiddleware"]`. A view that omits
  `permission_classes` must present a verified JWT instead of falling back to
  `AllowAny`.
- **S2.** Public endpoints keep working anonymously because they declare
  `AllowAny` explicitly. `TokenObtainPairView` subclasses keep their empty
  `permission_classes`. `CatalogStatView` (no explicit perms) stays usable by an
  authenticated tenant.
- **S3.** Auth endpoints are throttled per client IP with scoped rates:
  - customer login (`/api/public/<slug>/customers/login`) and platform login
    (`/api/auth/token/`): scope `auth-login`.
  - customer register (`/api/public/<slug>/customers/register`): scope
    `auth-register`.
  - forgot-password (`/api/v1/users/forgot-password/`) and reset-confirm
    (`/api/v1/users/reset-confirm/`): scope `auth-password-reset`.
  Exceeding the rate returns HTTP 429.
- **S4.** Rates are env-configurable with safe defaults: `THROTTLE_AUTH_LOGIN=10/min`,
  `THROTTLE_AUTH_REGISTER=5/min`, `THROTTLE_AUTH_PASSWORD_RESET=5/min`.
- **S5.** Throttle counters (Django cache) are cleared between tests so the
  suite never leaks 429s into unrelated tests.
- **S6.** The throttle identity comes from the trusted proxy hop (`NUM_PROXIES`,
  default 1, env `DJANGO_NUM_PROXIES`), not the raw `X-Forwarded-For`: a client
  that rotates that header must not get fresh guesses.

## Tasks

- **T1** (S1, S2) permission class + middleware flag + settings — done
- **T2** (S3, S4) throttled views — done
- **T3** (S5) conftest cache reset — done
- **T4** (S1–S5) tests RED→GREEN — done
- **T5** full suite + independent verifier — done (375 passed)
- **T6** (S6) trusted-proxy throttle identity + XFF regression — done

Risk: high (security item 2 — authentication/permissions).

## Log

- **L1** (user): "arranca por esos dos" — the two structural holes from the
  audit: rate limiting + `DEFAULT_PERMISSION_CLASSES`.
- **L2** Independent verifier found **B1 (blocker)**: with `NUM_PROXIES` unset,
  DRF keys throttling on the raw, client-supplied `X-Forwarded-For`; rotating it
  reset the bucket (13 attempts, 0×429). Fixed by adding `NUM_PROXIES`
  (default 1) and a regression test where the proxy appends the real hop.
- **L3** RED→GREEN evidence: new permission import error, 5 throttle tests
  failing without 429, XFF test failing `[401×…]` before the fix; then
  `375 passed` (15 new) and `manage.py check` clean.
- **L4** Non-blocking follow-ups recorded: refresh tokens accepted as Bearer
  (`UntypedToken`, pre-existing); customer and platform login share the
  `auth-login` scope; `LocMemCache` is per-process (needs shared cache for
  multiple workers).
