# APEXPAPER V2 — PART 6.1 BROWSER QA REPORT

- **Target URL**: `http://localhost:3000` (Production Next.js `next start` + FastAPI `uvicorn`)
- **Viewport**: `1440×900`
- **Host-Observed Facts**: `visited_origins: http://localhost:3000`, `blocked_origins: none`
- **Console / HTTP Errors**: `0` console errors, `0` HTTP 4xx/5xx responses during QA.

## Check-by-Check Live Browser Results

1. **Top Navigation Bar (`1440×900`)**:
   - After fixing responsive nav spacing in `TradingApp.tsx`, `Settings` (`x=780.86, width=70.45`) rendered completely unclipped to the left of the AI Command Bar (`x=856.46`).
2. **Backtest Center & Execution Policy Notice**:
   - Strategy selector populated with saved strategies; Execution Policy notice (`MARKET entries on next-bar open...`) rendered cleanly.
3. **Synchronous Backtest (`BTC-USD`, `15m`, `30` days)**:
   - Completed with `Status: COMPLETED` (`Source: REAL_BINANCE_HISTORICAL · 20.8 days`).
   - KPIs rendered (`15` trades, `13.3%` win rate, `$-9819.66` net P&L, `0.27` PF, `10.55%` max DD, `-2.51` Sharpe, `-2.62` Sortino, `20/100 (D)` Robustness, `-0.92` Recovery Factor).
   - Risk of Ruin rendered `N/A (<30 trades)`.
   - Equity Curve SVG, Drawdown Curve SVG, and Monthly Returns Breakdown rendered cleanly.
4. **Trades Tab & CSV Export**:
   - Side filter (`ALL`: 15, `LONG`: 15, `SHORT`: 0), Outcome filter (`Winners`: 2, `Losers`: 13), and Search (`"TP"`: 2, `"SL"`: 13, `"NONEXISTENT"`: 0) all worked accurately.
   - `Export CSV` downloaded `apexpaper_backtest_cbcfc1cc.csv` (`4.2 kB`) without errors.
5. **Walk-Forward & Robustness Tab**:
   - Rendered 3 Walk-Forward folds (`#1`–`#3`) with IS/OOS returns and OOS trade counts, plus `Robustness Diagnostics (20/100 · Grade D)` warnings/weaknesses.
6. **Monte Carlo & Sensitivity Tab**:
   - `Run Monte Carlo` updated P5/P50/P95 equity percentiles, P95 Max DD, Prob. Loss, and Prob. Breach across seeds (`42` and `43`).
   - `Run Grid` transitioned to `Running...` (~50–55s execution) and rendered all 16 SL × TP grid cells (`SL 1 / TP 2` through `SL 2.5 / TP 5`).
7. **Regimes & Compare Tab**:
   - Market Regime Breakdown rendered (`TRENDING`, `HIGH_VOLATILITY`, `RANGING`).
   - Cancelled runs are excluded from the Compare list.
   - Comparing `ETH-USD · 15m` vs `BTC-USD · 1d` rendered side-by-side cards and the yellow assumption warning: `⚠ Compared runs use different symbols or timeframes; metrics are not directly apples-to-apples.`
8. **Async Job + Cancel**:
   - Enabling `Async Job` and clicking `Run Backtest` transitioned status to `QUEUED` and revealed the `Cancel` button; clicking `Cancel` transitioned status to `CANCELLED`.
