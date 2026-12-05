# Session lifecycle & refresh-token revocation

Objective: make "revoke session" actually kill the refresh token, and stop a
refreshed access token from escaping revocation. Branch
`feat/catalogs-per-company-pr1-foundation`. Delivery: work-unit commits, no
push/PR. Test runner: pytest (`../.venv/Scripts/python.exe -m pytest`).

## Specs

- **S1.** Revoking a session (admin revoke, master revoke, session-cap
  eviction, password reset) invalidates its refresh token too: a revoked
  refresh must not mint new access tokens (401).
- **S2.** `/api/auth/token/refresh/` only succeeds if the presented refresh
  token's `jti` matches an **active** `SessionRecord` for that user; otherwise
  401.
- **S3.** A successful refresh updates that same `SessionRecord` to the new
  access `jti` and the rotated refresh `jti` (the previous refresh `jti` can no
  longer be replayed), without creating extra sessions (cap unaffected).
- **S4.** Server-side logout revokes the current session (access + refresh) for
  **both** tenant and master users: `POST /api/v1/users/logout/` for tenant
  tokens and `POST /api/master/logout/` for master tokens (a master token is
  403 on `/api/v1/`). The frontend calls the right endpoint on logout before
  clearing local state.
- **S5.** Backward compatibility: login, normal refresh and the existing
  session-cap test keep working; full suite green.

## Tasks

- **T1** (S2, S3) `refresh_jti` field + migration; store it at login; custom
  refresh serializer/view that binds refresh to the session and rotates. — done
- **T2** (S1) revoke paths invalidate the refresh (verified via S2 lookup). — done
- **T3** (S4) logout view + URLs (tenant `/api/v1/users/logout/`, master
  `/api/master/logout/`) + frontend `auth.logout()` routing by role. — done
- **T4** (S5) targeted tests + full suite. — done

## Log

- **L1** User: "proximo frente de auditoria" / "si arranca". Chosen front:
  session lifecycle / refresh-token revocation.
- **L2** Evidence: `SIMPLE_JWT` has `ROTATE_REFRESH_TOKENS=True` +
  `BLACKLIST_AFTER_ROTATION=False` and no blacklist app; `_register_session`
  stores only the access `jti`; `_session_revoked` only rejects recorded,
  revoked access jtis; the refresh endpoint is the stock
  `TokenRefreshView`. So a stolen refresh survives "revoke sessions" and mints
  a clean-jti access token. Frontend logout is client-side only.
- **L3** Design: `SessionRecord` stays one row per login. Add `refresh_jti`.
  Refresh looks up the active record by `(user, refresh_jti)`, then rewrites
  `jti`/`refresh_jti` to the new pair. Old access tokens stay valid until their
  own expiry (<=60 min) — inherent to stateless access tokens; not a regression.
- **L4** Implemented. `apps/tenancy/auth.py`: `_register_session` stores the
  refresh `jti`; `WorkZoneTokenRefreshSerializer` rejects a refresh that does
  not match an active `SessionRecord` (401 `session_revoked`) and rewrites the
  record to the rotated pair; `WorkZoneTokenRefreshView` wired in
  `config/urls.py`. `LogoutView` at `POST /api/v1/users/logout/` revokes the
  current access jti; `/api/v1/users/logout/` added to
  `PASSWORD_CHANGE_PATHS`. Migration `0010_sessionrecord_refresh_jti`. Front:
  `auth.logout()` calls the endpoint (best effort) then clears;
  `AdminLayout`/`LoginView` use it.
- **L5** Evidence: RED first — 4/6 session tests failed (replay 200, revoked
  refresh 200, admin revoke refresh 200, logout 404). GREEN after: 6 passed.
  `apps/tenancy + apps/common` 173 passed; full suite **403 passed**
  (397 + 6 new); `manage.py check` clean; frontend vitest 78 passed, build
  clean.
- **L6** Independent verifier (high risk items 2/3) on `259d556` vs baseline
  `e9324bd`: S1, S2, S3, S5 MET; S4 PARTIAL — blocker: a **master** session
  could not log out server-side. The master token is 403 on `/api/v1/`
  (`MASTER_TENANT_FORBIDDEN`) and the client omits its Authorization on `/v1/`
  (`frontend/src/api/client.ts`), so `/api/v1/users/logout/` was unreachable
  for masters and their 7-day refresh survived logout. Not a regression
  (baseline logout was 404 for all), but a gap in the new S4.
- **L7** Correction (one batch, blocker-scoped): added `POST /api/master/logout/`
  (reuses `LogoutView`) and `/api/master/logout/` in `PASSWORD_CHANGE_PATHS`;
  `auth.logout()` now picks `/master/logout/` when `merchantId === null`, else
  `/v1/users/logout/`. Added the verifier's durable probes to
  `test_session_lifecycle.py`: master logout (blocker regression), master
  revoke, cap eviction, password reset. Evidence: session tests **10 passed**,
  `apps/tenancy + apps/common` **177 passed**, full suite **407 passed**,
  `manage.py check` clean, frontend vitest **78 passed** + build clean.
- **L8** Recheck (verifier, blocker-only, HEAD `8a160ee`): **PASS**. Master
  logout 200 `{"revoked":1}` + refresh 401 + revoked access 401 on a master
  route; tenant logout still 200/401; master-on-`/v1/` boundary still 403
  `MASTER_TENANT_FORBIDDEN`; master logout after a refresh also revokes. No new
  blockers. Workspace clean.
