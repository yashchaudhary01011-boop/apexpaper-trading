# APEXPAPER V2 — PART 11: COPILOT KNOWN LIMITATIONS

1. **Deterministic Grounded Responses**:
   - `build_copilot_response` uses deterministic intent routing over real user database records rather than unconstrained free-form LLM generation, preventing hallucinated metrics at the cost of narrower conversational phrasing.
2. **Recommendation Patch Scope**:
   - `AIRecommendation` patches target top-level strategy config parameters (`sl_pct`, `higher_timeframe_filter`, `risk_per_trade_pct`); complex structural node edits should be made in Visual Builder or Code Lab.
3. **Full Regression & Live QA Deferred**:
   - Only essential Part 11 checks were executed; full regression and live browser QA are scheduled after Part 12.
4. **Paper Trading Only**:
   - Real-money broker execution remains disabled.
