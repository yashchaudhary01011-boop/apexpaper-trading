# APEXPAPER V2 — PART 7: CODE LAB IMPLEMENTATION REPORT

## 1. Summary
Implemented the complete **Code Lab** in ApexPaper V2, enabling users to author, validate, test, save, version, approve, backtest, and run custom Python trading strategies in an isolated sandbox integrated with `StrategyDSLv2`, `Validator`, `rule_engine`, `Backtester`, and `ApexPilotBotRunner` (strictly `PAPER_TRADING` only).

## 2. Backend Modules Created / Updated
- **Sandbox Engine** (`backend/app/apexpilot/code_sandbox.py`):
  - `validate_python_strategy_ast`: AST security gate blocking imports, dunder attributes (`__*`), dangerous builtins, oversized code (`> 16KB`), and missing `generate_signal(ctx)` entrypoint.
  - `evaluate_python_series_in_sandbox` & `evaluate_python_bar_in_sandbox`: Executes strategies in a separate `python -I` isolated subprocess with causal candle slicing (`candles[:i+1]`), precomputed indicator snapshots, safe `ta` (`sma`, `ema`, `rsi`, `cross_above`, `cross_below`) and `m` (`math`) helpers, `print()` log capture (`4KB` cap), and exact error line reporting.
  - `CODE_LAB_TEMPLATES`: 4 ready-made quantitative strategy templates (`ema_rsi_momentum`, `bb_mean_reversion`, `atr_breakout`, `custom_ta_helper`).
- **DSL & Validation** (`backend/app/apexpilot/dsl_v2.py`, `backend/app/apexpilot/validator.py`):
  - Added `python_code: Optional[str] = None` to `StrategyDSLv2` and preserved `python_code` in `compile_dsl_to_v1_config` for `author_mode == "CODE_LAB"`.
  - Updated `validate_strategy_dsl` to validate `python_code` via `validate_python_strategy_ast` while enforcing all server-side risk limits and `PAPER_TRADING` mode.
- **Deterministic Execution & Backtesting Parity** (`backend/app/apexpilot/rule_engine.py`, `backend/app/apexpilot/backtester.py`):
  - `evaluate_strategy_on_candles` routes `config["python_code"]` through `evaluate_python_bar_in_sandbox` with direction filtering (`BOTH`, `LONG`, `SHORT`).
  - `_simulate_candles_slice` pre-evaluates `python_code` causally via `evaluate_python_series_in_sandbox` for fast backtesting, Walk-Forward, OOS, and Sensitivity runs.
- **API Endpoints** (`backend/app/api/apexpilot.py`):
  - `GET /api/apexpilot/code-lab/templates`
  - `POST /api/apexpilot/code-lab/test`

## 3. Frontend Modules Created / Updated
- **Code Lab Editor** (`frontend/src/components/v2/CodeLabEditor.tsx`):
  - Python syntax highlighting, line numbers, error line highlighting, Tab indentation, `Ctrl+Space` autocomplete snippets (`ctx.*`, `ta.*`, `print`), template loader, `Test on {symbol} ({timeframe})` sandbox runner, execution logs console, and triggered signal preview.
- **Strategy Lab Integration** (`frontend/src/components/v2/StrategyLabView.tsx`):
  - Enabled the `Code Lab` tab (`supported: true`), wired `pythonCode` into `dslPreview` (`author_mode: "CODE_LAB"`), reload/edit support, validation, versioned save, approval, and Backtest Center handoff.
- **API Client** (`frontend/src/lib/api.ts`): Added `getCodeLabTemplates` and `testCodeLab`.

## 4. Essential Checks Executed
- `cd backend; .\.venv\Scripts\pytest.exe tests\test_v2_part7_code_lab.py -v`: **3 passed in 5.73s**
- `cd frontend; npx.cmd tsc --noEmit`: Exit code **0**
- `cd frontend; npm.cmd run build`: Exit code **0** (`Next.js 15.5.29`, 6/6 static pages generated)
