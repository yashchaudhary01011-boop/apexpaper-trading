# APEXPAPER — PERFORMANCE ENGINEERING & SAFE CODEBASE CLEANUP REPORT

## 1. Performance Audit Summary

A full repository audit across `frontend/src` and `backend/app` identified:
- **Eager Initial Bundle Bloat**: `TradingApp.tsx` eagerly imported 21 views/modals (including `lightweight-charts`, `VisualStrategyCanvas`, `CodeLabEditor`, `BacktestCenterView`, `BotControlCenterView`, `BetaAdminView`, and `OrderFlowFootprintView`) into the `/` route bundle.
- **High-Frequency Re-Render & Chart Churn**:
  - `useMarketStream.ts` updated React `ticks` and `health` state on every raw WebSocket frame without batching, triggering full `TradingApp` tree re-renders on every tick.
  - `CandlestickChart.tsx` destroyed and recreated Bid/Ask `IPriceLine` instances and updated React `legend` state on every tick, and mobile `CandlestickChart` passed an unmemoized `orders.filter(...)` array.
  - `TradingApp.tsx` session heartbeat effect depended on `[user, nav, mobileTab]`, regenerating `sessionKey` and re-firing `"session_started"` on every tab switch.
  - `OrderFlowFootprintView.tsx` lacked a request-sequence guard against rapid symbol/timeframe changes.
- **WebSocket Lifecycle Gaps**: `useMarketStream.ts` used a fixed `2000ms` reconnect timer (no exponential backoff), lacked a `pong`/activity timeout watchdog, did not validate incoming tick payloads or timestamp monotonicity, and did not mark `health.connected = false` on close. Backend `WebSocketBroadcaster.broadcast` sent messages sequentially and leaked `_admins` on dead-socket cleanup.
- **Backend & Database Bottlenecks**:
  - Duplicate `@router.get("/bots/{bot_id}/activity")` route in `backend/app/api/apexpilot.py`.
  - Unused `redis==5.2.1` and `python-multipart==0.0.20` in `backend/requirements.txt`.
  - Missing SQLite WAL mode / `busy_timeout` and missing composite indexes on hot `orders`, `positions`, `trades`, `apexpilot_*`, and `beta_user_sessions` queries.
  - N+1 `Position` query in `accounts.py:list_accounts`.
  - Sequential symbol + HTF candle fetching in `backtester.py`.
  - Bug in `execution.py:638` passing `quantity=close_qty` instead of `close_quantity=close_qty` to `close_position`.

---

## 2. Exact Deleted Files

| File | Reason |
|---|---|
| `frontend/src/components/ApexPilotView.tsx` | Legacy V1 view (1,310 lines / ~63.8 KB) with **0 static or dynamic imports** anywhere in `frontend/src` and not mounted in any `app/` route. Superseded by `v2/StrategyLabView.tsx`, `v2/BacktestCenterView.tsx`, `v2/BotControlCenterView.tsx`, and `v2/MarketplaceView.tsx`. |

---

## 3. Removed Dependencies

| File | Removed Package | Verification |
|---|---|---|
| `backend/requirements.txt` | `redis==5.2.1` | 0 imports/references across `backend/app` and `backend/tests` |
| `backend/requirements.txt` | `python-multipart==0.0.20` | 0 `Form`, `File`, `UploadFile`, or OAuth2 form handlers in `backend/app` |

*(All `frontend/package.json` dependencies are actively used; none removed.)*

---

## 4. Modified Files

### Frontend
- `frontend/src/components/TradingApp.tsx`: Converted 19 heavy views/modals (`CandlestickChart`, `Watchlist`, `OrderPanel`, `PositionsOrdersPanel`, `AnalyticsView`, `JournalView`, `PortfolioView`, `SettingsView`, `OnboardingTour`, `FeedbackModal`, `BetaAdminView`, `StrategyLabView`, `BacktestCenterView`, `BotControlCenterView`, `ApexPilotCopilotView`, `MarketplaceView`, `MarketsView`, `MyStrategiesView`, `LearnView`) to `next/dynamic` lazy chunks; fixed mobile `CandlestickChart` `pendingOrders` prop to use `pendingOrdersForChart`; wrapped `fxRateToUsd` in `useCallback`; stabilized 30s session heartbeat across tab switches.
- `frontend/src/components/CandlestickChart.tsx`: Dynamically imported `OrderFlowFootprintView` (`ssr: false`); throttled live-tick `setLegend` updates to max ~150ms; mutated Bid/Ask price lines in place with `applyOptions({ price })` instead of remove+create per tick; added `chartType` to oscillator sync deps with captured `mainChart` cleanup.
- `frontend/src/components/v2/StrategyLabView.tsx`: Dynamically imported `VisualStrategyCanvas`, `IndicatorBuilderPanel`, and `CodeLabEditor` (`ssr: false`).
- `frontend/src/components/OrderFlowFootprintView.tsx`: Added `reqSeqRef` sequence guard to discard stale out-of-order responses.
- `frontend/src/hooks/useMarketStream.ts`: Keyed connection on `user?.id`; added exponential backoff (`1s`–`30s`) with jitter, `15s` pong/activity timeout watchdog, payload/timestamp monotonicity validation, `100ms` tick state batching (preserving immediate `account_update`, `bot_signal`, `bot_notification`), `health.connected = false` on close, and clean handler teardown.
- `frontend/src/components/v2/HomeView.tsx`, `LearnView.tsx`, `MarketsView.tsx`: Removed unused imports.

### Backend
- `backend/app/core/database.py`: Added SQLite `timeout=30`, `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA busy_timeout=5000`, and 13 idempotent `CREATE INDEX IF NOT EXISTS` statements for hot `orders`, `positions`, `trades`, `apexpilot_*`, and `beta_user_sessions` queries.
- `backend/app/api/accounts.py`: Replaced N+1 per-account `Position` query in `list_accounts` with a single batched `Position.account_id.in_(acc_ids)` query.
- `backend/app/api/apexpilot.py`: Removed duplicate `@router.get("/bots/{bot_id}/activity")` route definition.
- `backend/app/services/ws_broadcaster.py`: Replaced sequential `await ws.send_text(...)` loop with concurrent `asyncio.gather` + `2.0s` per-socket timeout, and fixed `_admins.discard(ws)` leak on dead-socket cleanup.
- `backend/app/engine/execution.py`: Fixed `close_position(..., close_quantity=close_qty, ...)` keyword argument on multi-TP partial exits.
- `backend/app/apexpilot/backtester.py`: Parallelized symbol + HTF candle fetching via `asyncio.gather(...)`.

---

## 5. Before / After Performance Measurements

| Metric | Baseline | After Optimization | Delta |
|---|---|---|---|
| Next.js `/` Route Size | `125 kB` | `20.9 kB` | **-83.3% (-104.1 kB)** |
| Next.js `/` First Load JS | `231 kB` | `128 kB` | **-44.6% (-103 kB)** |
| `next build` Compile Time | `23.8s` | `22.0s` | `-1.8s` |
| `accounts.py:list_accounts` DB Queries | `1 + N` (per account) | `2` (batched `IN`) | Constant `O(1)` queries |
| WebSocket Tick State Flush Rate | Unbounded (per frame) | Batched (`100ms` / 10 Hz) | Eliminates burst re-renders |
| Lighthouse LCP / INP / CLS | Not measured | Not measured | Requires live browser run (deferred) |

---

## 6. Verification & Test Results

- `npx.cmd tsc --noEmit` (frontend): **PASS** (exit `0`).
- `npm.cmd run build` (frontend `next build`): **PASS** (exit `0`, static pages `/`, `/_not-found`, `/founder`, `/privacy` generated).
- `python -m py_compile` on all 6 modified backend modules: **PASS** (exit `0`).
- `pytest tests/test_v2_part41_parity_htf_logic.py tests/test_v2_part51_parity.py --noconftest -v`: **8 passed in 1.24s** (covers HTF confirmation, no-lookahead slicing, AND/OR logic, ATR stop-loss, multi-TP partial exits, and conservative gap/SL-TP fill parity).
- *Note on full `pytest` suite*: DB-backed integration tests using `conftest.py` (`test_paper_trading.db` on OneDrive) and AI-API tests (`test_ai_prompt_and_or_htf_and_needs_input`) timed out/stalled in the offline sandbox environment and were not run to completion.

---

## 7. Security & Regression Notes

- **Preserved**: JWT auth, RBAC & `/founder` protections, user/account isolation, server-side Risk Engine & Emergency Kill Switch, `StrategyDSLv2` validation & approval workflow, Python sandbox isolation, audit logs, and `PAPER_TRADING`-only execution.
- **Remaining Bottlenecks**: `code_sandbox.py:_run_worker` still executes `subprocess.run` synchronously when invoked from `evaluate_strategy_on_candles`, and `backtester.py` walk-forward/Monte Carlo loops remain CPU-bound inside the async job; offloading heavy backtests/sandbox runs to a worker process or `asyncio.to_thread` is recommended if concurrent multi-user load grows.
