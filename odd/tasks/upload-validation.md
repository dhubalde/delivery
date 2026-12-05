# Merchant logo upload validation

Objective: stop the merchant logo endpoint from storing unvalidated file bytes or arbitrary URLs.
Branch: `feat/catalogs-per-company-pr1-foundation`
Delivery strategy: `ask-on-risk` (default)
Test runner: `pytest apps -q` (backend)

## Specs

S1 — `POST /api/v1/merchant/logo/` with a real raster image (PNG/JPEG) stores it on `Merchant.logo`, clears `logo_url`, and answers `200`.

S2 — The same endpoint rejects non-image content (SVG, HTML masquerading as an image) with `400`, and stores nothing.

S3 — The endpoint rejects a file larger than 5 MB with `400`, and stores nothing.

S4 — The endpoint accepts an `https://` `logo_url`, stores it, and deletes any stored `logo` file. It rejects non-http(s) schemes (`javascript:`, `data:`, `ftp:`) with `400`.

S5 — A request with neither a file nor a `logo_url` still answers `400` (existing behavior preserved).

## Tasks

- T1 [S1-S5] Write regression tests first and observe RED — route: inline. Done: `backend/apps/tenancy/tests/test_merchant_logo_upload.py`, measured RED `5 failed / 3 passed`.
- T2 [S1-S4] Validate the upload in `MerchantLogoUploadView` reusing `MerchantSerializer` fields, plus a 5 MB cap and an http(s)-only URL scheme — route: inline. Done: GREEN `8 passed`.
- T3 [S1-S5] Full backend suite, Django check, frontend suite/build — route: inline. Done: `415 passed`, `check` clean, vitest `78 passed`, build OK.

## Log

L1 — User's original request, verbatim: "segui con el siguente frente!". The next security front selected was upload validation, after the payment webhook and ticket-rendering fronts were audited and discarded.

L2 — Audit finding: `MerchantLogoUploadView.post` (`backend/apps/tenancy/views.py`) assigned `request.FILES["logo"]` directly to `Merchant.logo` and `request.data["logo_url"]` directly to `Merchant.logo_url`, bypassing the `ImageField`/`URLField` validators that `MerchantSerializer` already applies on `PATCH /api/v1/merchant/`. A merchant admin could persist an SVG/HTML payload later served from `/media/merchant_logos/` as `image/svg+xml` — stored XSS on the app origin. This was the only raw `request.FILES` upload path in the backend. The product image path already validated via `ProductSerializer.image`.

L3 — Implementation: `_clean_logo_file` enforces a 5 MB cap (`MERCHANT_LOGO_MAX_BYTES`), then runs the `MerchantSerializer.logo` field (Django `ImageField` + Pillow). DRF's `ImageField` raises `django.core.exceptions.ValidationError` when called outside a serializer, so the helper converts it to a DRF `ValidationError`. `_clean_logo_url` runs `MerchantSerializer.logo_url` (`URLField`, which already rejects `javascript:`) and further restricts the scheme to `http`/`https`.

L4 — Verification evidence: RED `5 failed / 3 passed`; after implementation, the focused file `8 passed`, `apps/tenancy apps/common` `185 passed`, full suite `415 passed`, `manage.py check` clean, frontend vitest `78 passed` and `npm run build` clean.

L5 — Out of scope, still open (pre-existing, lower severity): `MasterCompanyDetailView.patch` assigns `logo_url` raw (`views.py:511-512`). It is master-only and `logo_url` is rendered as an `<img src>`, so it is not an upload path and not reachable by a merchant admin; recorded as a follow-up.
