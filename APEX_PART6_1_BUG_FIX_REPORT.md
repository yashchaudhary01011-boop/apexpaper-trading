# APEXPAPER V2 — PART 6.1 BUG FIX REPORT

## Bugs Identified & Fixed

### 1. Risk of Ruin Unreliable Formula & Small-Sample Behavior
- **Location**: `backend/app/apexpilot/backtest_analytics.py` (`compute_extended_metrics`)
- **Issue**: `risk_of_ruin_pct` was computed even on tiny trade counts (`n < 30`) and without normalizing expected edge per unit risked.
- **Fix**: Returned `None` when `n < 30` trades; normalized expected edge as `edge = (p * payoff - q) / max(payoff, 1.0)`. Updated `BacktestCenterView.tsx` to display `N/A (<30 trades)` when `risk_of_ruin_pct` is `null`.

### 2. Parameter Sensitivity Missing Causal HTF Slicing
- **Location**: `backend/app/api/apexpilot.py` (`run_backtest_sensitivity`)
- **Issue**: `run_backtest_sensitivity` called `_simulate_candles_slice` without fetching and causally slicing `htf_candles` via `_slice_htf_for_window`.
- **Fix**: Added `htf_candles` loading and causal `_slice_htf_for_window(htf_candles, c_bars, run.timeframe, htf_tf)` passing to `_simulate_candles_slice`.

### 3. Duplicate Async Backtest Submissions & Missing Restart Recovery
- **Locations**: `backend/app/api/apexpilot.py`, `backend/app/main.py`
- **Issue**: Submitting `async_mode=True` multiple times for the same strategy could queue duplicate concurrent runs; server restarts left `QUEUED`/`RUNNING` rows stuck indefinitely.
- **Fix**: Added `HTTP 409 Conflict` guard in `POST /api/apexpilot/backtest` when an active `QUEUED`/`RUNNING` run exists for `(user.id, strat.id)`. Added startup recovery in `main.py` (`lifespan`) marking stale `QUEUED`/`RUNNING` `BacktestRun` rows as `FAILED` (`"Interrupted by server restart; please re-run."`).

### 4. Backtest Center UI Async/Cancel Controls & Sensitivity Loading State
- **Location**: `frontend/src/components/v2/BacktestCenterView.tsx`
- **Issue**: UI lacked an `Async Job` toggle, live polling, and `Cancel` button; `Run Grid` lacked a loading indicator (`Running...`) during ~50s sensitivity computation and error surfacing; cancelled runs appeared in the Compare list with blank Net P&L.
- **Fix**: Added `Async Job` checkbox, `getBacktestDetail` polling, `Cancel` button (`api.cancelBacktest`), `sensLoading` disabled/loading state + `try/catch` error handling, explicit historical execution policy notice, and `status === "COMPLETED"` filtering on the Compare list.

### 5. Compare Endpoint Missing Symbol/Timeframe/Cost Assumption Warnings
- **Location**: `backend/app/api/apexpilot.py` (`compare_backtests`)
- **Issue**: `compare_backtests` only checked `initial_capital` and `spread_bps`, emitting no warning when comparing runs with different symbols, timeframes, leverage, commissions, or slippage.
- **Fix**: Expanded `assumption_warnings` checks to include `commission_bps`, `slippage_bps`, `leverage`, `timeframe`, and `symbols`.

### 6. Top Navigation Bar Clipping at `1440×900`
- **Location**: `frontend/src/components/TradingApp.tsx`
- **Issue**: At `1440×900`, the `Settings` nav button clipped to `"Sett"` next to the AI Command Bar (`Ctrl+K`) button.
- **Fix**: Adjusted nav button responsive sizing from `px-1.5 xl:px-2 text-[11px] xl:text-xs` to `px-1.5 2xl:px-2 text-[11px] 2xl:text-xs`, eliminating clipping at `1440×900`.
