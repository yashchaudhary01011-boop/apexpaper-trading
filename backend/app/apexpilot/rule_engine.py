"""Safe declarative rule engine & Strategy DNA fingerprinting (no eval/exec)."""
import hashlib
import json
from typing import Any, Dict, List, Optional, Tuple

from app.apexpilot.indicators import compute_indicator_snapshot
from app.market_data.base import NormalizedCandle


def compute_strategy_dna(config: Dict[str, Any]) -> str:
    """Deterministic SHA-256 fingerprint of a strategy configuration."""
    canonical = json.dumps(config, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _resolve_operand(val: Any, snap: Dict[str, Optional[float]]) -> Optional[float]:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        return snap.get(val)
    return None


def _eval_condition(cond: Dict[str, Any], snap: Dict[str, Optional[float]]) -> Tuple[bool, str]:
    op = cond.get("op", ">")
    left_key = cond.get("left")
    right_key = cond.get("right")

    l_val = _resolve_operand(left_key, snap)
    r_val = _resolve_operand(right_key, snap)
    if l_val is None or r_val is None:
        return False, ""

    label = cond.get("label") or f"{left_key} {op} {right_key}"

    if op == ">":
        ok = l_val > r_val
    elif op == "<":
        ok = l_val < r_val
    elif op == ">=":
        ok = l_val >= r_val
    elif op == "<=":
        ok = l_val <= r_val
    elif op == "==":
        ok = abs(l_val - r_val) < 1e-9
    elif op == "crosses_above":
        prev_l = snap.get(f"prev_{left_key}")
        prev_r = _resolve_operand(f"prev_{right_key}", snap) if isinstance(right_key, str) else r_val
        if prev_l is None or prev_r is None:
            return False, ""
        ok = prev_l <= prev_r and l_val > r_val
    elif op == "crosses_below":
        prev_l = snap.get(f"prev_{left_key}")
        prev_r = _resolve_operand(f"prev_{right_key}", snap) if isinstance(right_key, str) else r_val
        if prev_l is None or prev_r is None:
            return False, ""
        ok = prev_l >= prev_r and l_val < r_val
    else:
        return False, ""

    if ok:
        return True, f"{label} ({l_val:.4g} vs {r_val:.4g})"
    return False, ""


def evaluate_strategy_on_candles(
    config: Dict[str, Any], candles: List[NormalizedCandle]
) -> Tuple[Optional[str], List[str], Dict[str, Optional[float]], str]:
    """Evaluate validated strategy rules on `candles`.

    Returns: (signal_side: 'BUY'|'SELL'|None, satisfied_conditions, indicator_snapshot, explanation)
    """
    params = config.get("indicators", {})
    snap = compute_indicator_snapshot(candles, params)
    if not snap:
        return None, [], {}, "Insufficient historical candles for indicator evaluation."

    direction = config.get("direction", "BOTH").upper()

    if direction in ("BOTH", "LONG"):
        buy_rules: List[Dict[str, Any]] = config.get("buy_conditions", [])
        if buy_rules:
            satisfied: List[str] = []
            all_ok = True
            for rule in buy_rules:
                ok, desc = _eval_condition(rule, snap)
                if not ok:
                    all_ok = False
                    break
                satisfied.append(desc)
            if all_ok:
                reason = "BUY signal triggered: " + " AND ".join(satisfied)
                return "BUY", satisfied, snap, reason

    if direction in ("BOTH", "SHORT"):
        sell_rules: List[Dict[str, Any]] = config.get("sell_conditions", [])
        if sell_rules:
            satisfied_s: List[str] = []
            all_ok_s = True
            for rule in sell_rules:
                ok, desc = _eval_condition(rule, snap)
                if not ok:
                    all_ok_s = False
                    break
                satisfied_s.append(desc)
            if all_ok_s:
                reason = "SELL signal triggered: " + " AND ".join(satisfied_s)
                return "SELL", satisfied_s, snap, reason

    return None, [], snap, "No entry conditions satisfied on current bar."
