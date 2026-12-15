# APEXPAPER V1 + V2 — COMPLETE LIVE QA & E2E TESTING CHECKLIST
*(Do NOT execute until explicitly instructed.)*

## 1. Infrastructure, Auth & Security
- [ ] Verify `GET https://apexpaper-backend.onrender.com/health` returns `200`, `environment: "production"`, `execution_mode: "PAPER_TRADING_ONLY"`, `bot_runner_running: true`, and active `market_data`.
- [ ] Verify `GET https://apexpaper-backend.onrender.com/docs` returns `404` (Swagger disabled in production) and `X-Frame-Options: DENY` is present on frontend and backend.
- [ ] Test Demo Login (`Quick Launch Demo Account`), Registration/Login, and `/privacy` + `/founder` RBAC protection.

## 2. V1 Paper Trading Terminal & Order Flow Footprint
- [ ] Confirm live WebSocket stream updates ticks/quotes cleanly (`LIVE` for Crypto, honest `DELAYED`/`DERIVED` badges for NSE/MCX/FX).
- [ ] Place `MARKET`, `LIMIT`, `STOP`, and `STOP_LIMIT` paper orders with SL/TP/Trailing Stop; verify Positions, Orders, Trade Journal, and Balance/Equity updates.
- [ ] Switch `CandlestickChart` to **Footprint** mode on `BTC-USD`: verify live `COINBASE_MATCHES_L2` / `BINANCE_AGGTRADE_L2` candle levels, POC, Delta/CVD, step multipliers (`2x`), and L2 Liquidity (DOM).
- [ ] Switch to `NIFTY50` in Footprint mode: verify honest unsupported message (no fabricated order flow).

## 3. V2 Strategy Lab (Visual, Indicator, AI Architect, Code Lab)
- [ ] **Visual Builder**: Add/connect/move nodes, compile to `StrategyDSLv2`, validate, save draft.
- [ ] **Indicator Builder**: Configure nested `AND`/`OR` + 1H HTF confirmation, validate, save.
- [ ] **AI Strategy Architect**: Enter natural-language prompt, inspect generated DSL, validation, and explanations.
- [ ] **Code Lab**: Load a template, test syntax highlighting & `Ctrl+Space` autocomplete, run `Test on BTC-USD (15m)` in isolated sandbox, inspect `print()` logs & signals, verify `import os` is blocked, save & approve strategy.

## 4. V2 Backtest Center
- [ ] Run synchronous and `Async Job` backtests (test `Cancel` button on async job).
- [ ] Verify `Overview & Charts` (Equity/Drawdown SVGs, Risk of Ruin `N/A (<30 trades)`), `Trades` filters + `Export CSV`, `Walk-Forward & Robustness`, `Monte Carlo & Sensitivity` (`Run Grid`), and `Regimes & Compare` (with assumption warnings).

## 5. V2 Bot Engine & Risk Intelligence
- [ ] In `Bot Control Center`, verify starting a bot with an unapproved `DRAFT` strategy is blocked (`400`), then approve strategy and start bot (`ACTIVE`).
- [ ] Test **Create Bot**, **Edit Bot** (custom timeframe `1m`–`1d` + `Cap. Alloc ($)`), **Quick Timeframe Switcher**, **Pause/Stop**, **Scan Now**, **Duplicate**, **Delete**, and **Signals & Logs / Trades / Risk & Config** inspector tabs.
- [ ] Switch to **Risk Intelligence**: verify Risk Score, Combined Exposure, Capital Utilization, Correlation Groups, Bot-Wise Contribution, Persisted Risk Events, **Portfolio Kill Switch**, and **Resume Account**.

## 6. V2 Analytics & AI Copilot
- [ ] In **Analytics**: test UTC date & symbol filters, `Export CSV`, Sharpe/Sortino/Fee-Drag/Avg-Hold KPIs, Daily/Weekly/Monthly UTC P&L tabs, Strategy Ranking, and Evidence-Based Insights.
- [ ] In **ApexPilot**: test Portfolio-Wide and Bot-Specific chat persistence, `Sources:` attribution, and **Evidence-Based Recommendations** (`Analyze & Suggest` → `Accept as Draft` → verify new `DRAFT` version created without mutating approved v1).
- [ ] Confirm `0` console errors and `0` unexpected HTTP 4xx/5xx errors across `1440×900` desktop and `390×844` mobile viewports.
