# APEXPAPER V2 — PART 12: KNOWN OPERATIONAL RISKS & LIMITATIONS

1. **Render Free-Tier Cold Starts & Backups**:
   - `render.yaml` uses `plan: free`, which introduces ~30–50s idle cold starts and lacks automated daily PostgreSQL backups; upgrading to paid Starter/Standard Render plans is recommended before high-volume public traffic.
2. **In-Memory Rate Limiting & Single-Process Scheduler**:
   - `rate_limit.py` and `ApexPilotBotRunner` run in-process; horizontal multi-replica scaling would require Redis rate limiting and a distributed worker/lock.
3. **Market Data Feed Scope**:
   - Crypto pairs (`BTC-USD`, `ETH-USD`, etc.) stream live tick & L2 Order Flow from Coinbase/Binance; Indian Equities/MCX/Forex use Yahoo Finance / derived FX feeds (`DELAYED`/`DERIVED`) without L2 Order Flow.
4. **Historical Backtest Entry Order Types**:
   - Historical OHLC backtesting simulates `MARKET` entries on `next_bar.open`; `LIMIT`/`STOP`/`STOP_LIMIT` entries are supported in live `ExecutionEngine` only.
5. **Paper Trading Only**:
   - Real-money broker execution is intentionally disabled platform-wide.
