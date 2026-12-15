# APEXPAPER V2 — PART 11: COPILOT SECURITY REPORT

## 1. AI Governance & Non-Bypassable Controls
- **No Auto-Approval or Live Execution**: Accepting an `AIRecommendation` (`action="ACCEPT"`) creates a new `DRAFT` `StrategyVersion` (`approval_status = "DRAFT"`). It never auto-approves, never modifies active bots, and never mutates previously approved immutable strategy versions.
- **No Risk Override**: AI Copilot cannot execute orders, modify `TradingAccount` risk limits, or resume halted accounts.
- **No Fabricated Metrics**: Copilot responses are grounded directly in PostgreSQL/SQLite user records and explicitly label `[FACT]` vs `[AI SUGGESTION]` with `data_sources` attribution.
- **User Isolation**: All `/copilot/*` endpoints scope queries strictly by `user.id` (`test_part11_copilot_chat_history_recommendations_and_isolation` verifies `404` on cross-user recommendation access and empty cross-user history).
- **PAPER_TRADING Only**: Real-money broker execution remains disabled.
