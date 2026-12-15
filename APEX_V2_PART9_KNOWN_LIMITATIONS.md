# APEXPAPER V2 — PART 9: RISK & PORTFOLIO INTELLIGENCE KNOWN LIMITATIONS

1. **Multi-Account Aggregation**:
   - `GET /api/apexpilot/risk/dashboard` evaluates one selected `TradingAccount` at a time (`account_id`), along with all user-owned bots; cross-account combined equity aggregation is not aggregated into a single cross-account ledger.
2. **Correlation Groups Are Static Mappings**:
   - Correlation groups (`CRYPTO_MAJORS`, `INDIAN_INDICES_BANKS`, `PRECIOUS_METALS`, `ENERGY`, `FX_USD`) use deterministic symbol-group mappings rather than rolling statistical return correlation matrices.
3. **Full Regression & Live QA Deferred**:
   - Only essential Part 9 checks were executed; full regression and live browser QA are scheduled after Part 12.
4. **Paper Trading Only**:
   - Real-money broker execution remains disabled.
