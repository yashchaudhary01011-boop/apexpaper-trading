# APEXPAPER V2 — PART 6.1 VERIFICATION REPORT

## 1. Executive Summary
Part 6.1 audited and verified the Backtest Engine (`backend/app/apexpilot/backtester.py`), Extended Analytics (`backend/app/apexpilot/backtest_analytics.py`), Backtest API (`backend/app/api/apexpilot.py`), Server Startup Lifecycle (`backend/app/main.py`), and Backtest Center UI (`frontend/src/components/v2/BacktestCenterView.tsx`).

All critical verification checks passed, with 5 targeted fixes applied and re-verified via automated tests (`42 passed in 40.50s`), TypeScript type-checking, Next.js production build, and live browser QA at `http://localhost:3000` (`1440×900`).

---

## 2. Objective-by-Objective Verification

### 2.1 Trade Ledger, Partial Exits, Equity Curve & P&L Reconciliation
- **Verified in**: `backend/app/apexpilot/backtester.py` (`_simulate_candles_slice`), `backend/tests/test_v2_part61_verification.py::test_trade_ledger_and_equity_reconciliation`.
- Spread (`spread_bps`), commission (`commission_bps`), and slippage (`slippage_bps`) are deducted consistently on entry and exit fills.
- Multi-TP partial exits (`tp_levels`) close partial position sizes at each target and reconcile `net_pnl` against `fees` and `equity_curve[-1]["equity"]`.
- **Note**: If a position remains open at the final bar of `candles`, `balance` reflects the deducted entry fee while `trades` records closed trades only.

### 2.2 Metric Formulas & Risk of Ruin Reliability
- **Verified in**: `backend/app/apexpilot/backtest_analytics.py` (`compute_extended_metrics`), `backend/tests/test_v2_part61_verification.py::test_risk_of_ruin_reliability_guard`.
- Sharpe and Sortino ratios return `None` for small samples (`n < 5`).
- `risk_of_ruin_pct` was fixed to require `n >= 30` trades (returns `None` when `n < 30`) and uses normalized per-unit edge `(p * payoff - q) / max(payoff, 1.0)`.
- UI displays `"N/A (<30 trades)"` when `risk_of_ruin_pct` is `null`.

### 2.3 Walk-Forward, IS/OOS & Sensitivity Causal Separation
- **Verified in**: `backend/app/apexpilot/backtester.py` (`_slice_htf_for_window`), `backend/app/api/apexpilot.py` (`run_backtest_sensitivity`), `backend/tests/test_v2_part61_verification.py::test_sensitivity_causal_htf_slicing`.
- Walk-Forward, OOS folds, and Parameter Sensitivity (`run_backtest_sensitivity`) all causally slice higher-timeframe candles using `_slice_htf_for_window` so no HTF bar closing after the entry slice close timestamp is ever visible.

### 2.4 Async Jobs, Cancellation, Duplicate Submission, Isolation & Restart Recovery
- **Verified in**: `backend/app/api/apexpilot.py`, `backend/app/main.py`, `backend/tests/test_v2_part61_verification.py::test_async_duplicate_409_cancel_and_restart_recovery`, `backend/tests/test_v2_part6_backtesting.py::test_part6_backtest_api_lifecycle_csv_compare_and_isolation`.
- Duplicate async backtest submission for the same `(user.id, strategy.id)` while `QUEUED` or `RUNNING` returns `HTTP 409 Conflict`.
- `POST /api/apexpilot/backtests/{id}/cancel` transitions `QUEUED`/`RUNNING` jobs to `CANCELLED`.
- User isolation returns `HTTP 404` when another user requests a backtest run.
- Server startup (`lifespan` in `backend/app/main.py`) marks any leftover `QUEUED`/`RUNNING` `BacktestRun` rows as `FAILED` with `error_message="Interrupted by server restart; please re-run."`.

### 2.5 Historical Candle Quality & Execution Policy
- **Verified in**: `backend/app/apexpilot/backtester.py` (`_fetch_binance_paginated`, `_fetch_coinbase_paginated`).
- Fetched OHLC bars are sorted chronologically and deduplicated by `time` (UTC epoch seconds).
- Historical backtester simulates **`MARKET` entries on `next_bar.open`** with spread + slippage; `LIMIT`/`STOP`/`STOP_LIMIT` historical entry orders are unsupported in `backtester.py` (supported in live `ExecutionEngine`). This policy is explicitly displayed in `BacktestCenterView.tsx`.
- ATR SL, Multi-TP partial exits, conservative gap-through-stop fills, and SL-first simultaneous bar touch handling remain consistent with Part 5.1 parity tests.

---

## 3. PASS / FAIL Acceptance Matrix

| Check | Status | Evidence |
|---|---|---|
| All Backtest Center tabs QA'd in live browser | **PASS** | `http://localhost:3000` (1440×900), 0 console errors |
| Trade ledger, partial exits, fees & equity reconciliation | **PASS** | `test_trade_ledger_and_equity_reconciliation` |
| Metric formulas & Risk of Ruin reliability guard (`n < 30`) | **PASS** | `test_risk_of_ruin_reliability_guard` + UI `N/A (<30 trades)` |
| Walk-Forward, IS/OOS & Sensitivity causal HTF slicing | **PASS** | `test_sensitivity_causal_htf_slicing` + Part 4.2 tests |
| Async duplicate `409`, cancel, isolation & restart recovery | **PASS** | `test_async_duplicate_409_cancel_and_restart_recovery` |
| Historical candle chronology & dedup | **PASS** | `backtester.py` dedup + live `REAL_BINANCE_HISTORICAL` run |
| Historical entry-order support documented (`MARKET` only) | **PASS** | Explicit notice in `BacktestCenterView.tsx` & Known Limitations |
| ATR SL, Multi-TP & trailing stop parity | **PASS** | `test_v2_part51_parity.py` (3/3 passed) |
| Full backend pytest, `tsc --noEmit`, `next build` | **PASS** | 42/42 pytest, `tsc` exit 0, `next build` exit 0 |
