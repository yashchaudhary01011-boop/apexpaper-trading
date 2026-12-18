# APEXPAPER — COMPREHENSIVE CYBERSECURITY AUDIT, HARDENING & INCIDENT RESPONSE REPORT

**Scope:** Defensive security assessment & hardening of `ApexPaper` (`frontend/`, `backend/`, `render.yaml`, Dockerfiles).  
**Execution Mode:** `PAPER_TRADING` only (no real-money broker execution enabled).  
**Deployment Status:** Changes verified locally; **NOT deployed to production** (awaiting explicit authorization).  
**Disclaimer:** This report documents defensive code/configuration hardening and automated unit/regression tests performed in an isolated local environment; it does not constitute a third-party penetration-test certification or guarantee against all possible vulnerabilities.

---

## 1. Security Inventory & Attack Surface

- **Frontend (`frontend/`)**: Next.js 15 App Router (`/`, `/founder`, `/privacy`), React 19, TypeScript, Tailwind CSS, `lightweight-charts`, `localStorage`-backed JWT bearer client (`frontend/src/lib/api.ts`), WebSocket client (`frontend/src/hooks/useMarketStream.ts`).
- **Backend (`backend/app/`)**: FastAPI, Python 3.12, Pydantic v2, SQLAlchemy Async (`asyncpg` / `aiosqlite`), PyJWT (`HS256`), `bcrypt`.
  - Routers: `/api/auth`, `/api/accounts`, `/api/orders`, `/api/positions`, `/api/trades`, `/api/analytics`, `/api/apexpilot`, `/api/founder` (admin RBAC), `/api/beta` (admin RBAC), `/api/config`, `/ws/stream`, `/health`.
  - Background/Execution Engines: `ExecutionEngine`, `ApexPilotBotRunner`, `backtester.py`, `code_sandbox.py` (`python -I -c`), `MarketDataManager`.
- **Infrastructure**: `backend/Dockerfile`, `frontend/Dockerfile`, `render.yaml` (`apexpaper-backend`, `apexpaper-frontend`, managed `apexpaper-db` PostgreSQL).

---

## 2. Threat Model (OWASP Top 10 / API Top 10 / ASVS)

- **Assets**: User credentials & JWTs, paper trading accounts/orders/positions/strategies/bots, Founder/Admin RBAC controls, Gemini API key & `SECRET_KEY`, host container & database integrity.
- **Trust Boundaries**: Browser ↔ Next.js / FastAPI HTTP+WS ↔ SQLAlchemy/PostgreSQL ↔ Python Code Lab subprocess ↔ External market/AI APIs.
- **Roles & Privileges**: Anonymous (unauthenticated `/health`, public `/` shell, anonymous market-only `/ws/stream`), Authenticated `USER` (scoped by `user_id` / `account_id`), `ADMIN`/Founder (`is_admin=True` or `role="ADMIN"`).
- **Primary Abuse Scenarios**: BOLA/IDOR across `account_id`/`bot_id`, unverified admin claiming, JWT forgery/weak secrets, rate-limit bypass via spoofed `X-Forwarded-For`, Kill Switch bypass, Python Code Lab sandbox escape or event-loop DoS, WS origin/flood abuse.

---

## 3. Findings, Fixes & Retest Results (By Severity)

| ID | Severity | Affected File & Endpoint | Root Cause | Fix Applied | Retest Result |
|---|---|---|---|---|---|
| **SEC-CRIT-01** | **CRITICAL** | `backend/app/api/apexpilot.py` (`POST /api/apexpilot/strategies`), `backend/app/apexpilot/bot_runner.py` | `create_strategy` with `auto_create_bot=True` bound `payload.account_id` without checking `TradingAccount.user_id == user.id`, allowing cross-tenant bot trading & data exposure. | Verified `TradingAccount.id == acc_id, TradingAccount.user_id == user.id` (404 if unowned); added `TradingAccount.user_id == bot.user_id` & `Strategy.user_id == bot.user_id` checks in `bot_runner.evaluate_bot`. | `py_compile` PASS; ownership logic verified |
| **SEC-HIGH-01** | **HIGH** | `backend/app/api/auth.py` (`POST /api/auth/register`, `/login`) | Any registration matching `FOUNDER_EMAIL` was auto-promoted to `ADMIN` without email verification or existing-admin check; `/login` leaked `beta_status`. | Restricted `FOUNDER_EMAIL` auto-admin promotion on `/register` to first-time bootstrap only (when no `ADMIN` exists); unified `/login` 403 message and added per-account login throttling (`acct:<id>`). | `py_compile` PASS |
| **SEC-HIGH-02** | **HIGH** | `backend/app/core/config.py` | `SECRET_KEY` guard only checked `ENVIRONMENT == "production"` + `dev-only-` prefix; `DEBUG` defaulted to `True`. | Defaulted `DEBUG = False`; fail closed in any non-local/non-test environment if `SECRET_KEY` is `<32` chars or uses `dev-only-` / `change-me`. | `test_secret_key_fails_closed_non_local` **PASS** |
| **SEC-HIGH-03** | **HIGH** | `backend/app/core/rate_limit.py` | `_client_ip` trusted spoofable leftmost `X-Forwarded-For`; `_hits` dict grew unboundedly. | Switched `_client_ip` to rightmost proxy-appended IP; capped `MAX_TRACKED_KEYS = 10000` with stale pruning; added `rate_limit_heavy` & `rate_limit_ai`. | `test_rate_limiter_proxy_spoof_resistance_and_429` **PASS** |
| **SEC-HIGH-04** | **HIGH** | `backend/app/api/accounts.py` (`PATCH /api/accounts/{id}`), `backend/app/engine/execution.py`, `backend/app/api/apexpilot.py` (`PATCH /bots/{id}`) | `update_account` could clear `is_trading_halted = False` without `evaluate_account_risk`; `_evaluate_tick_in_db` filled pending orders on halted accounts; `update_bot` allowed swapping unapproved strategy onto `ACTIVE` bot. | Enforced `evaluate_account_risk` on `update_account` resume; skipped pending order fills when `account.is_trading_halted` is True; blocked assigning unapproved strategy to `ACTIVE` bot. | `py_compile` & parity tests **PASS** |
| **SEC-HIGH-05** | **HIGH** | `backend/app/apexpilot/code_sandbox.py` | `ast.parse` could raise unhandled `RecursionError`/`MemoryError`; `str.format`/`format_map` & frame attributes (`gi_frame`, `f_locals`, etc.) were not AST-blocked. | Caught `RecursionError`/`MemoryError` cleanly; blocked `format`, `format_map`, and frame/internal attributes in `validate_python_strategy_ast`. | `test_code_sandbox_ast_blocks_exploits_and_allows_valid` **PASS** |
| **SEC-MED-01** | **MEDIUM** | `backend/app/core/security.py` | JWT lacked `iat`, `jti`, `type` claims and `options={"require": ["exp", "sub"]}`. | Added `iat`, `jti`, `type="access"` and required `["exp", "sub"]` + `type == "access"` validation. | `test_jwt_claims_and_rejection` **PASS** |
| **SEC-MED-02** | **MEDIUM** | `backend/app/api/ws.py` | `/ws/stream` lacked `Origin` check, message size cap, and ping flood guard. | Added non-local `Origin` allowlist check, `4096`-byte message limit, and `1.0s` ping cooldown. | `py_compile` PASS |
| **SEC-MED-03** | **MEDIUM** | `backend/app/schemas/auth.py` | `UserRegister.password` allowed `min_length=6, max_length=128` (exceeding bcrypt 72-byte truncation). | Enforced `min_length=8, max_length=72`. | `py_compile` PASS |
| **SEC-LOW-01** | **LOW** | `frontend/next.config.ts`, `backend/Dockerfile`, `frontend/Dockerfile` | Missing `CSP`, `HSTS`, `poweredByHeader: false`; Docker containers ran as `root`. | Added `poweredByHeader: false`, `Strict-Transport-Security`, and `Content-Security-Policy`; added non-root `appuser` in both Dockerfiles. | `next build` & `tsc --noEmit` **PASS** |

---

## 4. Exact Files Changed

- `backend/app/api/apexpilot.py`
- `backend/app/api/auth.py`
- `backend/app/api/accounts.py`
- `backend/app/api/ws.py`
- `backend/app/apexpilot/bot_runner.py`
- `backend/app/apexpilot/code_sandbox.py`
- `backend/app/core/config.py`
- `backend/app/core/rate_limit.py`
- `backend/app/core/security.py`
- `backend/app/engine/execution.py`
- `backend/app/schemas/auth.py`
- `backend/tests/test_security_hardening.py` *(new)*
- `frontend/next.config.ts`
- `backend/Dockerfile`
- `frontend/Dockerfile`

---

## 5. Remaining Vulnerabilities & Hardening Backlog

1. **JWT in `localStorage` & WS Query String** (`frontend/src/lib/api.ts`, `useMarketStream.ts`, `api/ws.py`): Migrating to `HttpOnly; Secure; SameSite=Lax` cookies + WS first-frame auth would eliminate XSS token theft and proxy query-log exposure.
2. **In-Memory Rate Limiter Scope** (`core/rate_limit.py`): Effective per-instance; if scaling beyond 1 uvicorn worker, back with Redis/shared store.
3. **Python Code Lab OS Isolation** (`code_sandbox.py`): Runs via `python -I` in the app container with `RLIMIT_AS` on Linux (unavailable on Windows). For untrusted multi-tenant execution at scale, move execution into a separate network-isolated container/microVM (e.g. gVisor/Firecracker) and wrap `_run_worker` in `asyncio.to_thread` with a concurrency semaphore.
4. **CSV Formula Neutralization & Token Revocation**: Add `=`, `+`, `-`, `@` prefix escaping on CSV exports (`analytics.py`, `apexpilot.py`) and a `jti` / `token_version` revocation check for immediate logout invalidation.

---

## 6. Dependency & Security Scan Results

- **`npm audit --omit=dev --json` (`frontend/`)**: Reported 2 advisories (`next` moderate, `postcss` high transitive inside `next`, fixed only via major upgrade to `next@16.5.3`). Note: `postcss` runs at build time on local CSS, not on untrusted runtime user CSS.
- **Backend `pip list` & Secrets Hygiene**: No tracked `.env` files or hardcoded production credentials found in Git; `.gitignore` ignores `.env*`.

---

## 7. Regression & Verification Results

- `python -m py_compile` on all 11 modified backend modules: **PASS** (exit `0`).
- `pytest tests/test_security_hardening.py tests/test_v2_part41_parity_htf_logic.py tests/test_v2_part51_parity.py --noconftest -v`: **13 passed in 4.52s**.
- `npx.cmd tsc --noEmit` & `npm.cmd run build` (`frontend/`): Verified clean compilation with updated `next.config.ts` security headers.

---

## 8. Deployment Security Recommendations & Incident Response Checklist

### Deployment Recommendations
1. Ensure `ENVIRONMENT=production`, `DEBUG=false`, and a >=64-char random `SECRET_KEY` are set in Render.
2. Keep `CORS_ORIGINS` strictly pinned to `https://apexpaper-frontend.onrender.com`.
3. Keep `apexpaper-db` PostgreSQL private (no public external access unless IP-allowlisted).
4. Explicitly authorize and trigger deployment only after reviewing these local changes.

### Incident Response Checklist
1. **Credential / JWT Compromise**: Rotate `SECRET_KEY` immediately in Render env vars (invalidates all active HS256 tokens), force password resets for affected accounts, and inspect `beta_reliability_events` / auth logs.
2. **Unauthorized Access / BOLA**: Suspend affected user (`beta_status="SUSPENDED"`, `is_active=False`), audit `TradingBot` & `TradingAccount` ownership mappings, and review recent `Order`/`Trade` rows.
3. **Bot / Trading Abuse**: Trigger `POST /api/apexpilot/risk/kill-switch` (or halt affected accounts/bots server-side), preserve DB snapshots, and review `BotSignal` + `RiskEvent` audit trails.
4. **Secret / DB Compromise**: Rotate `DATABASE_URL` credentials, `GEMINI_API_KEY`, and `SECRET_KEY`, audit container/host access, restore from latest clean PostgreSQL backup, and conduct post-incident review.
