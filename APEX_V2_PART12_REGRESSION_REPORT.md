# APEXPAPER V2 — PART 12: FULL REGRESSION TEST REPORT

## 1. Backend Pytest Suite
- **Command**: `cd backend; .\.venv\Scripts\pytest.exe -v`
- **Result**: **53 passed in 32.62s** (`0` failed, `0` skipped)
- **Suites Covered**:
  - V1 Core Engine, PnL, Margin, Risk & Multi-Asset FX (`test_engine.py`, `test_phase2_engine_and_pnl.py`, `test_v1_production_readiness.py`)
  - Closed Beta & Founder Control Center (`test_closed_beta.py`, `test_founder_control_center.py`)
  - ApexPilot E2E (`test_apexpilot.py`)
  - Part 4 / 4.1 / 4.2 AI Strategy Architect, HTF Causal Slicing, AND/OR Logic (`test_v2_strategy_architect.py`, `test_v2_part41_parity_htf_logic.py`, `test_v2_part42_wf_htf_ai.py`)
  - Part 5 / 5.1 Visual Builder, ATR SL, Multi-TP Parity (`test_v2_part5_visual_builder.py`, `test_v2_part51_parity.py`)
  - Part 6 / 6.1 Backtest Analytics, Causal Sensitivity, Async 409/Cancel, Order Flow (`test_v2_part6_backtesting.py`, `test_v2_part61_verification.py`)
  - Part 7 Code Lab Sandbox (`test_v2_part7_code_lab.py`)
  - Part 8 Bot Engine (`test_v2_part8_bot_engine.py`)
  - Part 9 Risk & Portfolio Intelligence (`test_v2_part9_risk_intelligence.py`)
  - Part 10 Advanced Analytics (`test_v2_part10_analytics.py`)
  - Part 11 AI Copilot & Recommendations (`test_v2_part11_copilot.py`)
  - Part 12 Full Platform Integration & `/health` (`test_v2_part12_integration.py`)

## 2. Frontend Checks
- `cd frontend; npx.cmd tsc --noEmit`: Exit code **0**
- `cd frontend; npm.cmd run build`: Exit code **0** (`Next.js 15.5.29`, 6/6 static pages generated)
- **Live Browser / E2E QA**: Not executed in Part 12 (deferred to `APEX_V2_FINAL_LIVE_QA_E2E_CHECKLIST.md` upon explicit user instruction).
