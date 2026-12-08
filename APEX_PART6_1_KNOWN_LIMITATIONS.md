# APEXPAPER V2 — PART 6.1 KNOWN LIMITATIONS

1. **Historical Entry Order Types**:
   - `backend/app/apexpilot/backtester.py` simulates **`MARKET` entries on `next_bar.open`** (plus spread and slippage).
   - `LIMIT`, `STOP`, and `STOP_LIMIT` entry orders are **not simulated** in historical OHLC backtests; they are supported in the live tick-based `ExecutionEngine`.

2. **Persistent Job Recovery**:
   - Interrupted `QUEUED`/`RUNNING` `BacktestRun` jobs are **not automatically resumed** after a server restart. Instead, `backend/app/main.py` (`lifespan`) marks leftover `QUEUED`/`RUNNING` rows as `FAILED` with `"Interrupted by server restart; please re-run."` so no job remains stuck.

3. **Parameter Sensitivity Execution Latency**:
   - `POST /api/apexpilot/backtests/{id}/sensitivity` evaluates a 4×4 SL/TP grid (`16` parameter combinations) synchronously across in-sample and OOS windows, taking ~50–55 seconds on 2,000-bar datasets. The UI displays a disabled `Running...` state during execution.

4. **End-of-Window Open Position Accounting**:
   - If a simulated position remains open on the final candle of a backtest window, `balance` reflects the deducted entry fee while `trades` records closed trades only.

5. **Live Trading Disabled**:
   - Execution remains strictly `PAPER_TRADING` across all V1 and V2 workflows.
