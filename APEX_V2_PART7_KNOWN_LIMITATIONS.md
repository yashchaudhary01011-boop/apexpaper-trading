# APEXPAPER V2 — PART 7: CODE LAB KNOWN LIMITATIONS

1. **No Arbitrary Third-Party Python Libraries**:
   - For sandbox security, `import` statements are blocked; strategies use `ctx` (`close`, `open`, `high`, `low`, `volume`, `candles`, `indicators`, `htf`) and built-in `ta` (`sma`, `ema`, `rsi`, `cross_above`, `cross_below`) + `m` (`sqrt`, `log`, `exp`, `floor`, `ceil`, `fabs`) helpers.
2. **Windows Local Dev Memory Cap**:
   - POSIX `resource.RLIMIT_AS` applies on Linux production containers (Render); on Windows local dev, isolation relies on `python -I`, AST filtering, stripped `env`, and `subprocess` wall-clock timeout.
3. **Single-Process Subprocess Overhead**:
   - Live bot evaluation spawns a short-lived `python -I` subprocess per active `CODE_LAB` bot tick/bar (~50–80ms). High bot counts running `CODE_LAB` strategies concurrently would benefit from a persistent worker pool in a future phase.
4. **Deferred Full Browser/E2E QA**:
   - Per Part 7 instructions, full live browser QA and end-to-end regression testing are scheduled after Part 12.
