# APEXPAPER V2 — PART 7: CODE LAB SECURITY REPORT

## 1. Sandbox Isolation Architecture
User-submitted Python strategy code is **never** executed via unrestricted `exec()` inside the FastAPI application process:
1. **Static AST Security Gate** (`validate_python_strategy_ast` in `backend/app/apexpilot/code_sandbox.py`):
   - Rejects all `import` and `from ... import` statements (`FORBIDDEN_IMPORT`).
   - Rejects all dunder attribute/identifier access (`__*`, `FORBIDDEN_DUNDER`) to prevent Python object-model sandbox escapes.
   - Rejects dangerous builtins (`eval`, `exec`, `compile`, `open`, `input`, `__import__`, `getattr`, `setattr`, `delattr`, `globals`, `locals`, `vars`, `dir`, `breakpoint`, `exit`, `quit`, `memoryview`, `type`).
   - Enforces maximum code size (`16,000` characters) and requires `def generate_signal(ctx):`.
2. **Process & Environment Isolation**:
   - Runs in a dedicated subprocess using `python -I` (isolated mode) with a stripped environment (`PATH` / `SYSTEMROOT` only — zero database URLs, zero JWT secrets, zero API keys).
   - Injects a minimal whitelisted `__builtins__` dictionary and read-only JSON candle/indicator data via `stdin`.
3. **Resource Limits**:
   - POSIX `resource.setrlimit(RLIMIT_AS, 256 MB)` memory cap on Linux containers (e.g. Render Docker).
   - Hard wall-clock `subprocess.run(..., timeout=...)` (`3.0s` single-bar, `6.0s` UI test, `12.0s` backtest series).
   - `print()` log output capped at `4,096` bytes.
4. **Authorization, User Isolation & Risk Enforcement**:
   - All Code Lab endpoints require authenticated `get_current_user`.
   - Strategy ownership is enforced per `user.id`; all execution remains strictly `PAPER_TRADING` under server-side Risk Guardian limits.
