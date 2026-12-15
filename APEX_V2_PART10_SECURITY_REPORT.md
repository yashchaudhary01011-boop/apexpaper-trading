# APEXPAPER V2 — PART 10: ANALYTICS SECURITY REPORT

## 1. User & Account Isolation
- Both `GET /api/analytics/{account_id}/advanced` and `GET /api/analytics/{account_id}/export-csv` verify `TradingAccount.id == account_id` AND `TradingAccount.user_id == user.id` (`404` returned for cross-user access, verified in `test_part10_advanced_analytics_filters_csv_and_isolation`).
- Bot and Backtest queries inside `get_advanced_analytics` are also strictly scoped by `user.id`.

## 2. Data Integrity & Non-Fabrication
- Sharpe and Sortino return `None` when sample size `< 5` trades.
- Evidence-based insights emit an explicit `SAMPLE_SIZE` warning when `< 10` trades exist rather than fabricating conclusions.
- Insights are strictly separated from deterministic KPI calculations.
- Execution remains strictly `PAPER_TRADING` only.
