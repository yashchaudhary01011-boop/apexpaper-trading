# APEXPAPER V2 — PART 6.1 TEST REPORT

## 1. Backend Pytest Suite
- **Command**: `cd backend; .\.venv\Scripts\pytest.exe -v`
- **Result**: **42 passed in 40.50s** (0 failed, 0 skipped)
- **Suites Verified**:
  - `tests/test_apexpilot.py` (1 passed)
  - `tests/test_closed_beta.py` (1 passed)
  - `tests/test_engine.py` (6 passed)
  - `tests/test_founder_control_center.py` (1 passed)
  - `tests/test_phase2_engine_and_pnl.py` (3 passed)
  - `tests/test_v1_production_readiness.py` (2 passed)
  - `tests/test_v2_part41_parity_htf_logic.py` (5 passed)
  - `tests/test_v2_part42_wf_htf_ai.py` (4 passed)
  - `tests/test_v2_part51_parity.py` (3 passed)
  - `tests/test_v2_part5_visual_builder.py` (3 passed)
  - `tests/test_v2_part61_verification.py` (4 passed):
    - `test_trade_ledger_and_equity_reconciliation`
    - `test_risk_of_ruin_reliability_guard`
    - `test_sensitivity_causal_htf_slicing`
    - `test_async_duplicate_409_cancel_and_restart_recovery`
  - `tests/test_v2_part6_backtesting.py` (4 passed)
  - `tests/test_v2_strategy_architect.py` (5 passed)

## 2. Frontend TypeScript Check
- **Command**: `cd frontend; npx.cmd tsc --noEmit`
- **Result**: Exit code `0` (0 type errors)

## 3. Frontend Production Build
- **Command**: `cd frontend; npm.cmd run build`
- **Result**: Exit code `0` (`Next.js 15.5.29` compiled successfully in `11.7s`, 6/6 static pages generated)
