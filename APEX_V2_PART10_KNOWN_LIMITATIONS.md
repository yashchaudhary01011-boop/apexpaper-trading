# APEXPAPER V2 — PART 10: ANALYTICS KNOWN LIMITATIONS

1. **Trade-Level Slippage**:
   - The `Trade` table stores `gross_pnl`, `fees`, and `net_pnl`; execution slippage is stored on `Order`/`Fill` records rather than as a separate column on `Trade`, which is explicitly disclosed in `slippage_note`.
2. **Timeframe Breakdown on Manual Trades**:
   - Manual trades on `Trade` do not carry a chart timeframe field (unlike bot signals/backtest runs), so timeframe attribution is available on bot & backtest benchmarks.
3. **Full Regression & Live QA Deferred**:
   - Only essential Part 10 checks were executed; full regression and live browser QA are scheduled after Part 12.
4. **Paper Trading Only**:
   - Real-money broker execution remains disabled.
