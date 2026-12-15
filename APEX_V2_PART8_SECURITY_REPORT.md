# APEXPAPER V2 — PART 8: APEXPILOT BOT ENGINE SECURITY REPORT

## 1. Execution & Strategy Governance
- **Approved, Immutable Strategy Lock**: Unapproved `DRAFT` or `VALIDATED` strategies cannot start or execute in `ApexPilotBotRunner`. If a user edits an already-running strategy to create a new `DRAFT` v2, active bots continue executing the immutable `APPROVED` v1 `StrategyVersion` snapshot until the user explicitly approves v2.
- **AI Isolation**: AI Strategy Architect and ApexPilot cannot approve strategies, cannot bypass deterministic `validate_strategy_dsl`, and cannot place orders directly.
- **PAPER_TRADING Only**: All bot orders route through `ExecutionEngine.submit_order` against virtual `TradingAccount` balances; real-money broker execution is disabled.

## 2. Server-Side Risk Controls & User Isolation
- **Non-Bypassable Risk Limits**: `ApexPilotBotRunner.evaluate_bot` enforces per-bot `capital_allocation`, `risk_per_trade_pct`, `max_drawdown_pct`, `max_daily_loss_pct`, `max_open_positions`, `max_daily_trades`, `max_spread_bps`, `max_leverage`, loss cooldowns, and `max_correlated_positions` server-side.
- **Emergency Kill Switch**: `POST /api/apexpilot/bots/emergency-stop-all` immediately halts all `ACTIVE` bots owned by the authenticated user.
- **User Isolation**: Every bot CRUD, action, scan, and `/activity` endpoint filters strictly by `TradingBot.user_id == user.id` (verified by `test_part8_approved_immutable_strategy_capital_and_activity` returning `404` for cross-user access).
