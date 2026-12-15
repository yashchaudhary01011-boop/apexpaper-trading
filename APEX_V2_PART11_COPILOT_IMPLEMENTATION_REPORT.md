# APEXPAPER V2 — PART 11: AI TRADING INTELLIGENCE & COPILOT IMPLEMENTATION REPORT

## 1. Summary
Extended ApexPaper's existing AI Assistant (`backend/app/apexpilot/assistant.py`), API (`backend/app/api/apexpilot.py`), models (`backend/app/models/apexpilot.py`), and `ApexPilotCopilotView.tsx` into a persistent, portfolio-wide **AI Trading Copilot** with evidence-based recommendations (`PAPER_TRADING` only).

## 2. Backend Changes
- **Persistence Models** (`backend/app/models/apexpilot.py`, `backend/app/models/__init__.py`):
  - Added `CopilotMessage` (`apexpilot_copilot_messages`) storing user/assistant chat history, grounded `facts_json`, and `data_sources_json`.
  - Added `AIRecommendation` (`apexpilot_ai_recommendations`) storing evidence-backed suggestions (`PENDING` / `ACCEPTED` / `REJECTED`) and `suggested_patch_json`.
- **Grounded Copilot Engine** (`backend/app/apexpilot/assistant.py`):
  - Preserved `answer_bot_question(...)` and added `build_copilot_response(...)` & `generate_evidence_recommendations(...)`.
  - Connects to real user-authorized `TradingAccount`, `Position`, `Trade`, `Strategy`, `BacktestRun`, `TradingBot`, `BotSignal`, `RiskEvent`, and `compute_advanced_analytics` / `compute_portfolio_risk_report`.
  - Explicitly labels `[FACT]` vs `[AI SUGGESTION]` and cites `data_sources` on every response.
- **API Endpoints** (`backend/app/api/apexpilot.py`):
  - `GET /api/apexpilot/copilot/history`
  - `POST /api/apexpilot/copilot/chat`
  - `GET /api/apexpilot/copilot/recommendations`
  - `POST /api/apexpilot/copilot/recommendations/generate`
  - `POST /api/apexpilot/copilot/recommendations/{rec_id}/respond`

## 3. Frontend Changes
- **ApexPilotCopilotView & API Client** (`frontend/src/components/v2/ApexPilotCopilotView.tsx`, `frontend/src/lib/api.ts`):
  - Supports both Portfolio-Wide and Bot-Specific contexts, persistent chat history, `Sources:` attribution, and live **Evidence-Based Recommendations** (`Analyze & Suggest`, `Accept as Draft`, `Reject`) replacing the previous `PlannedBadge`.

## 4. Essential Checks Executed
- `pytest tests/test_v2_part11_copilot.py -v`: **1 passed in 2.54s**
- `npx.cmd tsc --noEmit`: Exit code **0**
- `npm.cmd run build`: Exit code **0** (`Next.js 15.5.29`, 6/6 static pages generated)
