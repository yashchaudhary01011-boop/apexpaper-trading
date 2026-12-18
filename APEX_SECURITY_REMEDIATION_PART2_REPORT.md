# APEXPAPER — SECURITY REMEDIATION PART 2 REPORT

**Status:** Implemented & Verified Locally (**NOT deployed to production**; awaiting explicit authorization)  
**Execution Mode:** `PAPER_TRADING` only

---

## 1. Priority 1 — Python Code Lab Isolation

- **External Isolated Runner Architecture**:
  - Created `backend/sandbox_runner.py` and `backend/Dockerfile.sandbox` to run user-submitted Python strategies in a **separate unprivileged container** (`sandboxuser`, no DB drivers, no app secrets, `X-Sandbox-Secret` authentication, `BoundedSemaphore(4)` concurrency cap, ephemeral `tempfile.TemporaryDirectory()`, `python -I`).
- **Fail-Closed Production Gate (`backend/app/core/config.py`, `backend/app/apexpilot/code_sandbox.py`, `backend/app/api/apexpilot.py`)**:
  - Added `SANDBOX_RUNNER_URL`, `SANDBOX_RUNNER_SECRET`, and `ALLOW_LOCAL_INPROCESS_SANDBOX` (default `False`).
  - In non-local/production environments without `SANDBOX_RUNNER_URL` (and unless `ALLOW_LOCAL_INPROCESS_SANDBOX=True`), `is_sandbox_execution_allowed()` **fails closed** and disables untrusted user Python execution (`503`), while keeping deterministic `StrategyDSLv2` / Visual / Indicator builders and `PAPER_TRADING` operational.
  - Added `asyncio.to_thread(...)` + `rate_limit_heavy` on `POST /api/apexpilot/code-lab/test`, `RLIMIT_CPU`/`RLIMIT_AS`/`RLIMIT_FSIZE`/`RLIMIT_NOFILE` on POSIX, and ephemeral temp-dir `cwd`.

---

## 2. Priority 2 — Authentication Architecture (Cookies, CSRF & WS Handshake)

- **HttpOnly Cookies + Double-Submit CSRF (`backend/app/api/auth.py`, `backend/app/api/deps.py`, `frontend/src/lib/api.ts`, `frontend/src/hooks/useAuth.ts`)**:
  - `POST /api/auth/register`, `/login`, and `/demo` now set `apexpaper_session` (`HttpOnly`, `Secure` in non-local envs, `SameSite=None` for cross-site Render HTTPS or `Lax` locally) and `apexpaper_csrf`.
  - `deps.py:get_current_user` accepts either `Authorization: Bearer <token>` (for API clients/migration) or `apexpaper_session` cookie, and enforces `X-CSRF-Token == apexpaper_csrf` (`hmac.compare_digest`) on all cookie-authenticated mutating requests (`POST`, `PUT`, `PATCH`, `DELETE`).
  - `frontend/src/lib/api.ts` sends `credentials: "include"` and attaches `X-CSRF-Token` from `apexpaper_csrf`; `useAuth.ts` verifies session via `api.me()` on mount even without `localStorage` tokens.
- **WebSocket First-Message Handshake (`backend/app/api/ws.py`, `frontend/src/hooks/useMarketStream.ts`)**:
  - `useMarketStream.ts` no longer sends `?token=` in the WebSocket URL. On `ws.onopen`, it sends `{"type": "auth", "token": ...}` (or relies on the `apexpaper_session` cookie during upgrade), which `ws.py` authenticates and binds to `ws_broadcaster`.

---

## 3. Priority 3 — Token Revocation (`token_version`)

- Added `token_version` (`Integer`, default `1`) to `User` (`backend/app/models/user.py`) with idempotent `ALTER TABLE` migration in `backend/app/core/database.py`.
- `create_access_token` embeds `"tv": user.token_version`.
- `deps.py:get_current_user` and `ws.py:_authenticate_ws_token` reject any token whose `"tv"` does not match `user.token_version`.
- `POST /api/auth/logout` increments `user.token_version += 1` and clears both auth and CSRF cookies, immediately invalidating all existing JWTs and WS sessions.

---

## 4. Priority 4 — Distributed Rate Limiting

- Upgraded `backend/app/core/rate_limit.py` with `DistributedRateLimiter` using `redis.asyncio` (`INCR` + `EXPIRE` atomic pipeline) whenever `REDIS_URL` is configured, with automatic fallback to bounded `InMemoryRateLimiter` (`MAX_TRACKED_KEYS = 10000`) if `REDIS_URL` is unset or Redis is unreachable.
- Re-added `redis==5.2.1` to `backend/requirements.txt`.
- Applied `rate_limit_heavy` to `/api/apexpilot/backtest` and `/api/apexpilot/code-lab/test`.

---

## 5. Priority 5 — CSV Formula Injection Neutralization

- Added `sanitize_csv_cell` in `backend/app/services/analytics.py` and applied it across all string cells in `export_analytics_csv` and `backend/app/api/apexpilot.py:export_backtest_csv`.
- Leading `=`, `+`, `-`, `@`, `\t`, `\r` in string values are prefixed with `'`, while legitimate numeric values (`int`/`float`) remain numeric.

---

## 6. Priority 6 — Dependency Security

- Verified `next@15.5.29` is installed (`next@15.5.31` is the latest 15.x release).
- The `postcss` advisories (`GHSA-6g55-p6wh-862q`, `GHSA-r28c-9q8g-f849`) reported by `npm audit` are transitive inside `next`'s build-time CSS pipeline and require a breaking major upgrade to `next@16.5.3`; avoided blind major upgrade per policy.

---

## 7. Priority 7 — Automated Security Regression Tests

`backend/tests/test_security_hardening.py` tests:
- JWT claims (`iat`, `jti`, `tv`, `type`) and rejection of expired, forged, unsigned (`alg=none`), and non-access tokens.
- Non-local `SECRET_KEY` fail-closed startup guard (`DEBUG=False`).
- Password hashing (`bcrypt`).
- Code Lab AST blocking (`import`, `format`, `format_map`, `gi_frame`, `open`, `eval`, `__class__`, `RecursionError`) + production fail-closed gate without `SANDBOX_RUNNER_URL`.
- Proxy-spoof-resistant `_client_ip` + `DistributedRateLimiter` fallback & `429`.
- CSV formula injection neutralization (`=`, `+`, `-`, `@`, `\t`, `\r`) + numeric preservation.
- Cookie + Double-Submit CSRF enforcement (`403` without `X-CSRF-Token`, `200` with matching header), `token_version` revocation (`401`), and `require_admin` RBAC (`403`).

---

## 8. Remaining Vulnerabilities & Deployment Requirements

1. **Deploy `sandbox_runner.py` (`Dockerfile.sandbox`)** as an isolated Render private service with `SANDBOX_RUNNER_URL` + `SANDBOX_RUNNER_SECRET` if Code Lab execution is desired in production; otherwise untrusted Python execution remains safely disabled.
2. **Provision Managed Redis** and set `REDIS_URL` for multi-worker distributed rate limiting.
3. **Full `localStorage` Retirement**: Once all users have migrated to cookie sessions, remove `localStorage` token storage from `frontend/src/lib/api.ts` completely.
