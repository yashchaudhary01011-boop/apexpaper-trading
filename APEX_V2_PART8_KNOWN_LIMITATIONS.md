# APEXPAPER V2 — PART 8: APEXPILOT BOT ENGINE KNOWN LIMITATIONS

1. **Full V1 Regression & Live E2E Deferred**:
   - Note that older V1 tests (such as `test_apexpilot.py` or `test_v1_production_readiness.py`) that enabled bots without calling `/approve` were NOT re-run in Part 8 because only essential Part 8 checks were executed; full regression and live browser QA are deferred until after Part 12.
2. **Trade History Attribution**:
   - `GET /api/apexpilot/bots/{bot_id}/activity` attributes closed `Trade` rows to a bot via `Trade.account_id == bot.account_id` and `Trade.strategy_tag == strategy.name`; if two bots on the same account share the exact same strategy name, their closed trade histories are displayed together.
3. **Single-Container Scheduler Loop**:
   - `ApexPilotBotRunner` runs as an in-process `asyncio` loop inside FastAPI (`5s` interval). Scaling to multiple backend replicas would require a distributed lock or dedicated worker queue.
4. **Live Trading Disabled**:
   - Execution remains strictly `PAPER_TRADING` only.
