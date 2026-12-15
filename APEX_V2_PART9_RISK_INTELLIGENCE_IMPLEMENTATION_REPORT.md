# APEXPAPER V2 — PART 9: ADVANCED RISK & PORTFOLIO INTELLIGENCE IMPLEMENTATION REPORT

## 1. Summary
Extended ApexPaper's existing server-side Risk Engine (`backend/app/engine/risk.py`), Execution Engine (`backend/app/engine/execution.py`), Bot Runner (`backend/app/apexpilot/bot_runner.py`), and Bot Control Center (`BotControlCenterView.tsx`) with portfolio-wide risk intelligence, dynamic volatility-aware position sizing, persisted `RiskEvent` audit logs, and a Portfolio Emergency Kill Switch (`PAPER_TRADING` only).

## 2. Backend Changes
- **RiskEvent Persistence** (`backend/app/models/apexpilot.py`, `backend/app/models/__init__.py`):
  - Added `RiskEvent` table (`apexpilot_risk_events`) storing `user_id`, `account_id`, `bot_id`, `event_type`, `severity`, `symbol`, `message`, `details_json`, and `created_at`.
- **Portfolio Risk Intelligence & Dynamic Sizing** (`backend/app/engine/risk.py`):
  - Preserved `evaluate_account_risk(...)` and added `compute_dynamic_position_size(...)` (scales down position risk proportionally when `ATR > 3%` of price), `record_risk_event(...)`, `get_symbol_correlation_group(...)`, and `compute_portfolio_risk_report(...)` (combined USD exposure, capital utilization %, gross leverage, symbol & correlation concentration, bot-wise contribution, deterministic 0–100 risk score, and real-time alerts).
- **Server-Side Enforcement** (`backend/app/engine/execution.py`, `backend/app/apexpilot/bot_runner.py`):
  - `ExecutionEngine.submit_order` persists `ACCOUNT_HALT` `RiskEvent` rows on drawdown/daily-loss halts.
  - `ApexPilotBotRunner.evaluate_bot` uses `compute_dynamic_position_size` capped by per-bot `capital_allocation` and persists `BOT_DRAWDOWN_HALT` / `BOT_DAILY_LOSS_HALT` `RiskEvent` rows.
- **API Endpoints** (`backend/app/api/apexpilot.py`):
  - `GET /api/apexpilot/risk/dashboard`
  - `POST /api/apexpilot/risk/kill-switch`
  - `POST /api/apexpilot/risk/resume-account`

## 3. Frontend Changes
- **Risk Dashboard** (`frontend/src/components/v2/RiskDashboardView.tsx`, `frontend/src/components/v2/BotControlCenterView.tsx`, `frontend/src/lib/api.ts`):
  - Added `[Bots | Risk Intelligence]` view switcher in Bot Control Center displaying Portfolio Risk Score, Combined Exposure, Capital Utilization, Gross Leverage, Drawdown/Daily P&L caps, Real-Time Alerts, Correlation Group Exposure, Bot-Wise Contribution, Persisted Risk Events Audit Log, Portfolio Kill Switch, and Resume Account controls.

## 4. Essential Checks Executed
- `pytest tests/test_v2_part9_risk_intelligence.py -v`: **2 passed in 2.04s**
- `npx.cmd tsc --noEmit`: Exit code **0**
- `npm.cmd run build`: Exit code **0** (`Next.js 15.5.29`, 6/6 static pages generated)
