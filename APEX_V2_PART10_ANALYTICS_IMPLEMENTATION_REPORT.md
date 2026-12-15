# APEXPAPER V2 — PART 10: ADVANCED ANALYTICS & PERFORMANCE INTELLIGENCE IMPLEMENTATION REPORT

## 1. Summary
Extended ApexPaper's existing analytics service (`backend/app/services/analytics.py`), router (`backend/app/api/analytics.py`), and `AnalyticsView.tsx` to deliver strategy-wise, bot-wise, and portfolio-wise performance intelligence over real stored trades, bots, and backtest runs (`PAPER_TRADING` only).

## 2. Backend Changes
- **Advanced Analytics Service** (`backend/app/services/analytics.py`):
  - Preserved `compute_analytics(account, trades)` for V1 compatibility.
  - Added `compute_advanced_analytics(...)`: UTC-normalized `start_date`/`end_date` filtering, `symbol`/`strategy` filtering, Sharpe & Sortino ratios (returning `None` for `< 5` trades), gross vs net P&L and fee drag %, average/max holding duration (minutes), UTC Daily/Weekly/Monthly P&L breakdowns, consecutive losing streak & overtrading-day detection, strategy performance ranking, bot-wise summary, backtest benchmark comparison, and evidence-based insights (with explicit `< 10` trade sample-size guard).
  - Added `export_analytics_csv(trades)` generating RFC-4180 CSV with UTC timestamps, gross/net P&L, fees, R-multiple, holding duration, strategy tag, and close reason.
- **API Endpoints** (`backend/app/api/analytics.py`):
  - `GET /api/analytics/{account_id}/advanced`
  - `GET /api/analytics/{account_id}/export-csv`

## 3. Frontend Changes
- **AnalyticsView & API Client** (`frontend/src/components/AnalyticsView.tsx`, `frontend/src/lib/api.ts`):
  - Added UTC date range & symbol filters, `Export CSV` button, Sharpe/Sortino/Gross-vs-Net/Fee-Drag/Avg-Hold KPI tiles, Evidence-Based Insights panel, Daily/Weekly/Monthly UTC P&L toggle, and Strategy Performance Ranking alongside existing equity curve and symbol/strategy/side breakdowns.

## 4. Essential Checks Executed
- `pytest tests/test_v2_part10_analytics.py -v`: **1 passed in 2.77s**
- `npx.cmd tsc --noEmit`: Exit code **0**
- `npm.cmd run build`: Exit code **0** (`Next.js 15.5.29`, 6/6 static pages generated)
