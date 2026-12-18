"""Pure stdlib worker source executed inside `python -I -c` for ApexPaper Code Lab."""

SANDBOX_WORKER = r'''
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
