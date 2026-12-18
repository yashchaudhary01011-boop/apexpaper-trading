"""Isolated, resource-limited Python Sandbox for ApexPaper V2 Code Lab.

Security model:
1. Strict AST static analysis before execution:
   - Blocks all `import` / `from ... import` statements.
   - Blocks dunder attribute access (`__*`) and dangerous builtins (`eval`, `exec`, `open`, etc.).
   - Requires `def generate_signal(ctx):` entrypoint.
2. Subprocess isolation (`python -I` isolated mode, empty environment, no DB/secrets/network).
3. POSIX RLIMIT_AS memory cap (256 MB) where supported + strict wall-clock timeout.
4. Strictly causal evaluation: bar `i` sees ONLY `candles[:i+1]`.
"""
import ast
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx
from app.core.config import get_settings
from app.apexpilot.sandbox_worker import SANDBOX_WORKER as _SANDBOX_WORKER
from app.market_data.base import NormalizedCandle

_LOCAL_SANDBOX_SEM = threading.BoundedSemaphore(4)


def is_sandbox_execution_allowed() -> Tuple[bool, str]:
    settings = get_settings()
    if settings.SANDBOX_RUNNER_URL.strip():
        return True, ""
    if settings.ENVIRONMENT.lower().strip() in {"development", "dev", "local", "test"}:
        return True, ""
    if settings.ALLOW_LOCAL_INPROCESS_SANDBOX:
        return True, ""
    return (
        False,
        "Untrusted Python Code Lab execution is disabled in this environment until an isolated sandbox runner (SANDBOX_RUNNER_URL) is configured.",
    )

MAX_CODE_CHARS = 16000
MAX_LOG_CHARS = 4096

FORBIDDEN_CALLS = {
    "eval",
    "exec",
    "compile",
    "open",
    "input",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "dir",
    "breakpoint",
    "exit",
    "quit",
    "memoryview",
    "type",
}

CODE_LAB_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "ema_rsi_momentum",
        "name": "EMA 20/50 + RSI Momentum",
        "description": "Goes BUY on EMA 20/50 bullish crossover when RSI > 52; SELL on bearish crossover when RSI < 48.",
        "timeframe": "15m",
        "code": '''def generate_signal(ctx):
    """Return ('BUY' | 'SELL' | None, reason_str)."""
    ind = ctx["indicators"]
    ema_fast = ind.get("ema_fast")
    ema_slow = ind.get("ema_slow")
    prev_fast = ind.get("prev_ema_fast")
    prev_slow = ind.get("prev_ema_slow")
    rsi = ind.get("rsi")

    if None in (ema_fast, ema_slow, prev_fast, prev_slow, rsi):
        return None, "Waiting for indicator warmup"

    if prev_fast <= prev_slow and ema_fast > ema_slow and rsi > 52:
        print(f"BUY signal @ {ctx['close']} | RSI={rsi:.1f}")
        return "BUY", f"EMA cross up + RSI {rsi:.1f} > 52"

    if prev_fast >= prev_slow and ema_fast < ema_slow and rsi < 48:
        print(f"SELL signal @ {ctx['close']} | RSI={rsi:.1f}")
        return "SELL", f"EMA cross down + RSI {rsi:.1f} < 48"

    return None, "No crossover"
''',
    },
    {
        "id": "bb_mean_reversion",
        "name": "Bollinger + RSI Mean Reversion",
        "description": "Buys oversold dips below lower Bollinger Band (RSI < 32); shorts overbought spikes above upper band (RSI > 68).",
        "timeframe": "15m",
        "code": '''def generate_signal(ctx):
    close = ctx["close"]
    ind = ctx["indicators"]
    bb_low = ind.get("bb_lower")
    bb_high = ind.get("bb_upper")
    rsi = ind.get("rsi")

    if None in (bb_low, bb_high, rsi):
        return None, "Warming up BB/RSI"

    if close < bb_low and rsi < 32:
        print(f"Oversold reversion BUY @ {close} (RSI {rsi:.1f})")
        return "BUY", f"Close {close:.2f} < BB Lower {bb_low:.2f} & RSI {rsi:.1f}"

    if close > bb_high and rsi > 68:
        print(f"Overbought reversion SELL @ {close} (RSI {rsi:.1f})")
        return "SELL", f"Close {close:.2f} > BB Upper {bb_high:.2f} & RSI {rsi:.1f}"

    return None, "Inside Bollinger Bands"
''',
    },
    {
        "id": "atr_breakout",
        "name": "ATR Volatility Breakout",
        "description": "Detects range expansion when candle body exceeds 1.2x ATR in trend direction.",
        "timeframe": "1h",
        "code": '''def generate_signal(ctx):
    candles = ctx["candles"]
    if len(candles) < 20:
        return None, "Need >= 20 bars"

    bar = candles[-1]
    prev_high = max(c["high"] for c in candles[-11:-1])
    prev_low = min(c["low"] for c in candles[-11:-1])
    atr = ctx["indicators"].get("atr") or 0.0
    body = abs(bar["close"] - bar["open"])

    if atr <= 0:
        return None, "ATR unavailable"

    if bar["close"] > prev_high and body > 1.1 * atr:
        print(f"Breakout BUY above {prev_high:.2f}")
        return "BUY", f"10-bar high breakout with {body:.2f} > 1.1x ATR"

    if bar["close"] < prev_low and body > 1.1 * atr:
        print(f"Breakdown SELL below {prev_low:.2f}")
        return "SELL", f"10-bar low breakdown with {body:.2f} > 1.1x ATR"

    return None, "No ATR breakout"
''',
    },
    {
        "id": "custom_ta_helper",
        "name": "Custom SMA + Volume Surge",
        "description": "Uses sandboxed `ta.sma()` and volume spike filter across causal candles.",
        "timeframe": "15m",
        "code": '''def generate_signal(ctx):
    closes = [c["close"] for c in ctx["candles"]]
    vols = [c["volume"] for c in ctx["candles"]]
    if len(closes) < 25:
        return None, "Need >= 25 bars"

    fast_sma = ta.sma(closes, 10)
    slow_sma = ta.sma(closes, 25)
    avg_vol = sum(vols[-21:-1]) / 20.0

    if fast_sma is None or slow_sma is None or avg_vol <= 0:
        return None, "Insufficient data"

    vol_ratio = vols[-1] / avg_vol
    if fast_sma > slow_sma and vol_ratio >= 1.5 and closes[-1] > closes[-2]:
        print(f"Volume surge BUY: {vol_ratio:.2f}x avg vol")
        return "BUY", f"SMA10 > SMA25 with {vol_ratio:.2f}x volume surge"

    if fast_sma < slow_sma and vol_ratio >= 1.5 and closes[-1] < closes[-2]:
        print(f"Volume surge SELL: {vol_ratio:.2f}x avg vol")
        return "SELL", f"SMA10 < SMA25 with {vol_ratio:.2f}x volume surge"

    return None, "No volume-confirmed trend"
''',
    },
]


def validate_python_strategy_ast(code: str) -> Dict[str, Any]:
    """Statically validate user Python strategy code before any execution."""
    errors: List[Dict[str, Any]] = []
    if not code or not code.strip():
        return {
            "valid": False,
            "errors": [{"line": 1, "code": "EMPTY_CODE", "message": "Python strategy code cannot be empty."}],
        }
    if len(code) > MAX_CODE_CHARS:
        return {
            "valid": False,
            "errors": [{"line": 1, "code": "CODE_TOO_LARGE", "message": f"Code exceeds {MAX_CODE_CHARS} character limit."}],
        }

    try:
        tree = ast.parse(code, mode="exec")
    except (RecursionError, MemoryError):
        return {
            "valid": False,
            "errors": [{"line": 1, "code": "INVALID_AST", "message": "Code nesting exceeds sandbox complexity limit."}],
        }
    except SyntaxError as exc:
        return {
            "valid": False,
            "errors": [
                {
                    "line": exc.lineno or 1,
                    "offset": exc.offset or 0,
                    "code": "SYNTAX_ERROR",
                    "message": exc.msg or "Invalid Python syntax.",
                }
            ],
        }

    FORBIDDEN_ATTRS = {"format", "format_map", "gi_frame", "cr_frame", "ag_frame", "f_locals", "f_globals", "f_back", "f_builtins", "func_globals", "func_code"}
    has_entrypoint = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            errors.append(
                {
                    "line": getattr(node, "lineno", 1),
                    "code": "FORBIDDEN_IMPORT",
                    "message": "Imports are disabled in the ApexPaper Python sandbox. Use `ctx` and `ta` helpers.",
                }
            )
        elif isinstance(node, ast.FunctionDef) and node.name == "generate_signal":
            has_entrypoint = True
            if len(node.args.args) < 1:
                errors.append(
                    {
                        "line": node.lineno,
                        "code": "INVALID_SIGNATURE",
                        "message": "`generate_signal(ctx)` must accept `ctx` as its first argument.",
                    }
                )
        elif isinstance(node, ast.Attribute) and (node.attr.startswith("__") or node.attr in FORBIDDEN_ATTRS):
            errors.append(
                {
                    "line": getattr(node, "lineno", 1),
                    "code": "FORBIDDEN_DUNDER",
                    "message": f"Access to attribute `{node.attr}` is forbidden in sandbox.",
                }
            )
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_CALLS:
            errors.append(
                {
                    "line": getattr(node, "lineno", 1),
                    "code": "FORBIDDEN_BUILTIN",
                    "message": f"Builtin `{node.id}` is disabled in sandbox.",
                }
            )
        elif isinstance(node, ast.Name) and node.id.startswith("__"):
            errors.append(
                {
                    "line": getattr(node, "lineno", 1),
                    "code": "FORBIDDEN_DUNDER",
                    "message": f"Dunder identifier `{node.id}` is forbidden in sandbox.",
                }
            )

    if not has_entrypoint:
        errors.append(
            {
                "line": 1,
                "code": "MISSING_ENTRYPOINT",
                "message": "Define `def generate_signal(ctx):` returning `('BUY' | 'SELL' | None, reason)`.",
            }
        )

    return {"valid": len(errors) == 0, "errors": errors}


_SANDBOX_WORKER = r'''
import json, math, sys, traceback

try:
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
    resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
except Exception:
    pass

class _SafeTA:
    @staticmethod
    def sma(values, period):
        if len(values) < period or period <= 0:
            return None
        return sum(values[-period:]) / float(period)

    @staticmethod
    def ema(values, period):
        if len(values) < period or period <= 0:
            return None
        k = 2.0 / (period + 1.0)
        val = sum(values[:period]) / float(period)
        for v in values[period:]:
            val = v * k + val * (1.0 - k)
        return val

    @staticmethod
    def rsi(values, period=14):
        if len(values) <= period or period <= 0:
            return None
        gains, losses = 0.0, 0.0
        for i in range(len(values) - period, len(values)):
            diff = values[i] - values[i - 1]
            if diff >= 0:
                gains += diff
            else:
                losses -= diff
        if losses == 0:
            return 100.0
        rs = (gains / period) / (losses / period)
        return 100.0 - (100.0 / (1.0 + rs))

    @staticmethod
    def cross_above(prev_a, a, prev_b, b):
        if None in (prev_a, a, prev_b, b):
            return False
        return prev_a <= prev_b and a > b

    @staticmethod
    def cross_below(prev_a, a, prev_b, b):
        if None in (prev_a, a, prev_b, b):
            return False
        return prev_a >= prev_b and a < b

class _SafeMath:
    sqrt = staticmethod(math.sqrt)
    log = staticmethod(math.log)
    exp = staticmethod(math.exp)
    floor = staticmethod(math.floor)
    ceil = staticmethod(math.ceil)
    fabs = staticmethod(math.fabs)

def main():
    payload = json.loads(sys.stdin.read())
    code = payload["code"]
    candles = payload["candles"]
    snapshots = payload["snapshots"]
    indices = payload["indices"]
    htf = payload.get("htf") or {}

    logs = []
    def safe_print(*args, **kwargs):
        line = " ".join(str(a) for a in args)
        if sum(len(x) for x in logs) < 4096:
            logs.append(line[:300])

    safe_builtins = {
        "abs": abs, "min": min, "max": max, "sum": sum, "len": len, "round": round,
        "int": int, "float": float, "bool": bool, "str": str,
        "list": list, "dict": dict, "tuple": tuple, "set": set,
        "range": range, "enumerate": enumerate, "zip": zip, "sorted": sorted,
        "any": any, "all": all, "isinstance": isinstance, "None": None,
        "True": True, "False": False, "print": safe_print,
    }
    ns = {"__builtins__": safe_builtins, "ta": _SafeTA(), "m": _SafeMath()}
    try:
        exec(compile(code, "<code_lab>", "exec"), ns, ns)
    except Exception as exc:
        tb = traceback.extract_tb(exc.__traceback__)
        ln = tb[-1].lineno if tb else 1
        print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}", "line": ln, "logs": logs}))
        return

    fn = ns.get("generate_signal")
    if not callable(fn):
        print(json.dumps({"ok": False, "error": "Missing generate_signal(ctx) function.", "line": 1, "logs": logs}))
        return

    results = []
    for idx in indices:
        bar = candles[idx]
        ctx = {
            "close": bar["close"],
            "open": bar["open"],
            "high": bar["high"],
            "low": bar["low"],
            "volume": bar["volume"],
            "time": bar["time"],
            "candles": candles[: idx + 1],
            "indicators": snapshots[str(idx)] if str(idx) in snapshots else {},
            "htf": htf,
        }
        try:
            out = fn(ctx)
            if isinstance(out, (tuple, list)):
                sig = out[0] if len(out) > 0 else None
                reason = str(out[1]) if len(out) > 1 and out[1] is not None else "Python signal"
            else:
                sig = out
                reason = "Python signal"
            if sig is not None:
                sig = str(sig).upper()
                if sig not in ("BUY", "SELL"):
                    sig = None
            results.append({"index": idx, "time": bar["time"], "price": bar["close"], "signal": sig, "reason": reason[:200]})
        except Exception as exc:
            tb = traceback.extract_tb(exc.__traceback__)
            ln = tb[-1].lineno if tb else 1
            print(json.dumps({"ok": False, "error": f"Runtime error at bar {idx}: {type(exc).__name__}: {exc}", "line": ln, "logs": logs}))
            return

    print(json.dumps({"ok": True, "results": results, "logs": logs}))

if __name__ == "__main__":
    main()
'''


def _run_worker(payload: Dict[str, Any], timeout_sec: float = 8.0) -> Dict[str, Any]:
    allowed, reason = is_sandbox_execution_allowed()
    if not allowed:
        return {"ok": False, "error": reason, "line": 1, "logs": []}

    settings = get_settings()
    runner_url = settings.SANDBOX_RUNNER_URL.strip().rstrip("/")
    if runner_url:
        headers = {"Content-Type": "application/json"}
        if settings.SANDBOX_RUNNER_SECRET:
            headers["X-Sandbox-Secret"] = settings.SANDBOX_RUNNER_SECRET
        try:
            with httpx.Client(timeout=timeout_sec + 2.0) as client:
                resp = client.post(f"{runner_url}/execute", json=payload, headers=headers)
                if resp.status_code != 200:
                    return {"ok": False, "error": f"Sandbox runner rejected execution ({resp.status_code}).", "line": 1, "logs": []}
                return resp.json()
        except Exception as exc:
            return {"ok": False, "error": f"Isolated sandbox runner unavailable: {exc}", "line": 1, "logs": []}

    if not _LOCAL_SANDBOX_SEM.acquire(timeout=2.0):
        return {"ok": False, "error": "Sandbox concurrency limit reached. Please retry.", "line": 1, "logs": []}
    try:
        with tempfile.TemporaryDirectory(prefix="apexpaper_sb_") as tmpdir:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", _SANDBOX_WORKER],
                input=json.dumps(payload),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                cwd=tmpdir,
                env={"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")},
            )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Sandbox execution timed out after {timeout_sec}s.", "line": 1, "logs": []}
    except Exception as exc:
        return {"ok": False, "error": f"Sandbox launch error: {exc}", "line": 1, "logs": []}
    finally:
        _LOCAL_SANDBOX_SEM.release()

    if proc.returncode != 0 and not proc.stdout.strip():
        return {"ok": False, "error": (proc.stderr or "Sandbox process exited abnormally")[:400], "line": 1, "logs": []}

    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {"ok": False, "error": "Malformed sandbox output.", "line": 1, "logs": []}


def evaluate_python_series_in_sandbox(
    code: str,
    candles: List[NormalizedCandle],
    indicator_params: Dict[str, Any],
    indices: List[int],
    timeout_sec: float = 12.0,
) -> Dict[str, Any]:
    """Evaluate user Python code causally across specified bar indices in a single isolated subprocess."""
    ast_check = validate_python_strategy_ast(code)
    if not ast_check["valid"]:
        first_err = ast_check["errors"][0]
        return {"ok": False, "error": first_err["message"], "line": first_err.get("line", 1), "errors": ast_check["errors"], "logs": [], "results": []}

    from app.apexpilot.rule_engine import compute_indicator_snapshot

    candle_dicts = [
        {
            "time": c.time,
            "open": c.open,
            "high": c.high,
            "low": c.low,
            "close": c.close,
            "volume": c.volume,
        }
        for c in candles
    ]
    snapshots: Dict[str, Dict[str, Optional[float]]] = {}
    for idx in indices:
        if 0 <= idx < len(candles):
            snapshots[str(idx)] = compute_indicator_snapshot(candles[: idx + 1], indicator_params)

    started = time.perf_counter()
    res = _run_worker(
        {
            "code": code,
            "candles": candle_dicts,
            "snapshots": snapshots,
            "indices": [i for i in indices if 0 <= i < len(candles)],
        },
        timeout_sec=timeout_sec,
    )
    res["runtime_ms"] = round((time.perf_counter() - started) * 1000.0, 2)
    res["snapshots"] = snapshots
    return res


def evaluate_python_bar_in_sandbox(
    code: str,
    candles: List[NormalizedCandle],
    indicator_params: Dict[str, Any],
) -> Tuple[Optional[str], List[str], Dict[str, Optional[float]], str]:
    """Single-bar wrapper matching `evaluate_strategy_on_candles` return signature."""
    if not candles:
        return None, [], {}, "Insufficient historical candles."
    idx = len(candles) - 1
    out = evaluate_python_series_in_sandbox(code, candles, indicator_params, [idx], timeout_sec=3.0)
    snap = (out.get("snapshots") or {}).get(str(idx), {})
    if not out.get("ok"):
        return None, [], snap, f"Code Lab sandbox error (line {out.get('line', 1)}): {out.get('error', 'Failed')}"
    results = out.get("results") or []
    if not results:
        return None, [], snap, "No signal returned."
    r = results[0]
    sig = r.get("signal")
    reason = r.get("reason") or "Python Code Lab"
    return sig, ([f"python_code_lab: {reason}"] if sig else []), snap, reason
