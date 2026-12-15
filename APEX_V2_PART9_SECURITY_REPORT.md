# APEXPAPER V2 — PART 9: RISK & PORTFOLIO INTELLIGENCE SECURITY REPORT

## 1. Non-Bypassable Server-Side Enforcement
- **Pre-Order Risk Gate**: Every manual and automated paper order passes through `ExecutionEngine.submit_order` -> `evaluate_account_risk(...)` on the backend. Halted accounts (`is_trading_halted == True`) are blocked with `HTTP 403`.
- **Resume Guard**: `POST /api/apexpilot/risk/resume-account` re-evaluates `evaluate_account_risk(...)` before clearing `is_trading_halted`; accounts still breaching drawdown or daily-loss limits cannot be resumed (`HTTP 400`).
- **AI Isolation**: AI features can explain or recommend adjustments, but have zero ability to modify risk limits, resume halted accounts, or bypass `ExecutionEngine` checks.
- **User Isolation & Paper Only**: All `/risk/*` endpoints scope queries strictly by `user.id` (`404` on cross-user access, verified in `test_part9_risk_dashboard_kill_switch_resume_and_isolation`), and execution remains strictly `PAPER_TRADING`.
