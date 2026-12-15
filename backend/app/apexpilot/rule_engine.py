"""Safe declarative rule engine, AND/OR nested groups, HTF no-lookahead filter & Strategy DNA."""
import hashlib
import json
from typing import Any, Dict, List, Optional, Tuple

from app.apexpilot.indicators import compute_indicator_snapshot
from app.market_data.base import NormalizedCandle

TF_SECONDS: Dict[str, int] = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
}


def compute_sl_tp_prices(
    entry_price: float,
    side: str,
    config: Dict[str, Any],
    atr_value: Optional[float] = None,
) -> Tuple[Optional[float], Optional[float], List[Dict[str, Any]], Optional[str]]:
    """Shared deterministic SL / TP / Multi-TP price calculator for Backtester & Bot Runner.

    Returns (sl_price, tp_price, tp_targets, reject_reason).
    """
    if entry_price <= 0:
        return None, None, [], "Invalid entry price <= 0."

    sl_type = str(config.get("sl_type", "PERCENT")).upper()
    if sl_type == "ATR":
        if atr_value is None or atr_value <= 0:
            return None, None, [], "ATR value unavailable or <= 0 at decision time."
        mult = float(config.get("atr_multiplier", 1.5))
        dist = atr_value * mult
        sl_price = (entry_price - dist) if side == "BUY" else (entry_price + dist)
    else:
        sl_pct = float(config.get("sl_pct", 1.5))
        sl_price = entry_price * (1.0 - sl_pct / 100.0) if side == "BUY" else entry_price * (1.0 + sl_pct / 100.0)

    if sl_price <= 0:
        return None, None, [], "Computed stop-loss price <= 0."
    if side == "BUY" and sl_price >= entry_price:
        return None, None, [], "Stop-loss placed on wrong side of BUY entry."
    if side == "SELL" and sl_price <= entry_price:
        return None, None, [], "Stop-loss placed on wrong side of SELL entry."

    tp_pct = float(config.get("tp_pct", 3.0))
    tp_price = entry_price * (1.0 + tp_pct / 100.0) if side == "BUY" else entry_price * (1.0 - tp_pct / 100.0)

    raw_targets = config.get("tp_targets") or []
    tp_targets: List[Dict[str, Any]] = []
    for idx, t in enumerate(raw_targets):
        t_pct = float(t.get("tp_pct", tp_pct))
        c_pct = float(t.get("close_pct", 100.0))
        t_px = entry_price * (1.0 + t_pct / 100.0) if side == "BUY" else entry_price * (1.0 - t_pct / 100.0)
        tp_targets.append({
            "index": idx,
            "tp_pct": t_pct,
            "close_pct": c_pct,
            "price": round(t_px, 6),
        })
    if tp_targets:
        tp_price = tp_targets[-1]["price"]

    return round(sl_price, 6), round(tp_price, 6), tp_targets, None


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


def eval_condition_group(
    rules: List[Dict[str, Any]],
    logic: str,
    snap: Dict[str, Optional[float]],
) -> Tuple[bool, List[str]]:
    """Evaluate a list of conditions or nested condition groups using AND or OR logic."""
    if not rules:
        return False, []
    op = (logic or "AND").upper()
    if op not in ("AND", "OR"):
        return False, []

    satisfied: List[str] = []
    if op == "AND":
        for item in rules:
            if isinstance(item, dict) and "conditions" in item:
                ok, sub_sat = eval_condition_group(item.get("conditions", []), item.get("logic", "AND"), snap)
            else:
                ok, desc = _eval_condition(item, snap)
                sub_sat = [desc] if ok and desc else []
            if not ok:
                return False, []
            satisfied.extend(sub_sat)
        return True, satisfied

    # OR logic: at least one condition/group must pass
    for item in rules:
        if isinstance(item, dict) and "conditions" in item:
            ok, sub_sat = eval_condition_group(item.get("conditions", []), item.get("logic", "AND"), snap)
        else:
            ok, desc = _eval_condition(item, snap)
            sub_sat = [desc] if ok and desc else []
        if ok:
            satisfied.extend(sub_sat)
    return (len(satisfied) > 0), satisfied


def evaluate_htf_confirmation(
    side: str,
    entry_bar_time: int,
    entry_timeframe: str,
    htf_timeframe: str,
    htf_candles: Optional[List[NormalizedCandle]],
    params: Dict[str, Any],
    custom_rule: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, Dict[str, Any]]:
    """Evaluate higher-timeframe confirmation using ONLY completed HTF candles (no lookahead)."""
    entry_sec = TF_SECONDS.get(entry_timeframe, 900)
    htf_sec = TF_SECONDS.get(htf_timeframe, 3600)
    entry_close_time = entry_bar_time + entry_sec

    if not htf_candles:
        return False, {
            "htf_timeframe": htf_timeframe,
            "status": "MISSING_OR_STALE_HTF",
            "reason": f"Missing {htf_timeframe} candles for higher-timeframe confirmation.",
        }

    # Strictly filter to COMPLETED HTF candles whose close_time <= current entry bar close_time
    completed = [c for c in htf_candles if (c.time + htf_sec) <= entry_close_time]
    if len(completed) < 10:
        return False, {
            "htf_timeframe": htf_timeframe,
            "status": "MISSING_OR_STALE_HTF",
            "completed_bars": len(completed),
            "reason": f"Insufficient completed {htf_timeframe} candles ({len(completed)} < 10).",
        }

    latest_htf = completed[-1]
    htf_age_sec = entry_close_time - (latest_htf.time + htf_sec)
    if htf_age_sec > (2 * htf_sec):
        return False, {
            "htf_timeframe": htf_timeframe,
            "status": "MISSING_OR_STALE_HTF",
            "completed_htf_bar_time": latest_htf.time,
            "age_sec": htf_age_sec,
            "reason": f"Latest completed {htf_timeframe} candle is stale (gap={htf_age_sec}s > {2 * htf_sec}s).",
        }

    merged_params = dict(params)
    if custom_rule and custom_rule.get("indicators"):
        for ind in custom_rule["indicators"]:
            if isinstance(ind, dict) and ind.get("id"):
                merged_params[ind["id"]] = ind.get("params", {}).get("period", 20)

    htf_snap = compute_indicator_snapshot(completed, merged_params)
    if not htf_snap:
        return False, {
            "htf_timeframe": htf_timeframe,
            "status": "MISSING_OR_STALE_HTF",
            "reason": f"Unable to compute {htf_timeframe} indicator snapshot.",
        }

    # Custom HTF conditions if configured
    if custom_rule:
        conds = custom_rule.get("long_conditions", []) if side == "BUY" else custom_rule.get("short_conditions", [])
        logic = str(custom_rule.get("logic", "AND")).upper()
        if conds:
            confirmed, sat = eval_condition_group(conds, logic, htf_snap)
            basis = f" {logic} ".join(sat) if sat else "custom HTF condition not met"
            return confirmed, {
                "htf_timeframe": htf_timeframe,
                "status": "CONFIRMED" if confirmed else "REJECTED",
                "completed_htf_bar_time": latest_htf.time,
                "basis": basis,
                "reason": f"{htf_timeframe} {'confirmed' if confirmed else 'rejected'} {side}: {basis}",
            }

    htf_close = htf_snap.get("close")
    htf_ema_trend = htf_snap.get("ema_trend")
    htf_ema_fast = htf_snap.get("ema_fast")
    htf_ema_slow = htf_snap.get("ema_slow")

    if htf_close is not None and htf_ema_trend is not None:
        confirmed = (htf_close > htf_ema_trend) if side == "BUY" else (htf_close < htf_ema_trend)
        basis = f"HTF close ({htf_close:.4g}) vs EMA_trend ({htf_ema_trend:.4g})"
    elif htf_ema_fast is not None and htf_ema_slow is not None:
        confirmed = (htf_ema_fast > htf_ema_slow) if side == "BUY" else (htf_ema_fast < htf_ema_slow)
        basis = f"HTF ema_fast ({htf_ema_fast:.4g}) vs ema_slow ({htf_ema_slow:.4g})"
    else:
        return False, {
            "htf_timeframe": htf_timeframe,
            "status": "MISSING_OR_STALE_HTF",
            "reason": f"Insufficient {htf_timeframe} bars for trend indicator.",
        }

    return confirmed, {
        "htf_timeframe": htf_timeframe,
        "status": "CONFIRMED" if confirmed else "REJECTED",
        "completed_htf_bar_time": latest_htf.time,
        "basis": basis,
        "reason": f"{htf_timeframe} {'confirmed' if confirmed else 'rejected'} {side}: {basis}",
    }


def evaluate_strategy_on_candles(
    config: Dict[str, Any],
    candles: List[NormalizedCandle],
    htf_candles: Optional[Any] = None,
) -> Tuple[Optional[str], List[str], Dict[str, Optional[float]], str]:
    """Shared deterministic evaluator for backtester, bot runner, and signal preview.

    `htf_candles` may be a List[NormalizedCandle] (single HTF) or Dict[timeframe, List[NormalizedCandle]].
    Returns: (signal_side: 'BUY'|'SELL'|None, satisfied_conditions, indicator_snapshot, explanation)
    """
    params = config.get("indicators", {})
    if config.get("python_code"):
        from app.apexpilot.code_sandbox import evaluate_python_bar_in_sandbox
        sig_side, satisfied, snap, reason = evaluate_python_bar_in_sandbox(
            config["python_code"], candles, params
        )
        direction = config.get("direction", "BOTH").upper()
        if direction == "LONG" and sig_side == "SELL":
            return None, [], snap, "SELL signal filtered by LONG-only direction."
        if direction == "SHORT" and sig_side == "BUY":
            return None, [], snap, "BUY signal filtered by SHORT-only direction."
        return sig_side, satisfied, snap, reason

    snap = compute_indicator_snapshot(candles, params)
    if not snap:
        return None, [], {}, "Insufficient historical candles for indicator evaluation."

    direction = config.get("direction", "BOTH").upper()
    entry_tf = str(config.get("timeframe", "15m"))
    htf_tf = config.get("higher_timeframe_filter")
    htf_rules: Optional[List[Dict[str, Any]]] = config.get("htf_rules")

    candidate_side: Optional[str] = None
    candidate_satisfied: List[str] = []
    candidate_logic = "AND"

    if direction in ("BOTH", "LONG"):
        buy_rules: List[Dict[str, Any]] = config.get("buy_conditions", [])
        buy_logic = str(config.get("buy_logic", "AND")).upper()
        ok, sat = eval_condition_group(buy_rules, buy_logic, snap)
        if ok:
            candidate_side = "BUY"
            candidate_satisfied = sat
            candidate_logic = buy_logic

    if candidate_side is None and direction in ("BOTH", "SHORT"):
        sell_rules: List[Dict[str, Any]] = config.get("sell_conditions", [])
        sell_logic = str(config.get("sell_logic", "AND")).upper()
        ok_s, sat_s = eval_condition_group(sell_rules, sell_logic, snap)
        if ok_s:
            candidate_side = "SELL"
            candidate_satisfied = sat_s
            candidate_logic = sell_logic

    if not candidate_side:
        return None, [], snap, "No entry conditions satisfied on current bar."

    def _pick_htf_bars(tf: str) -> Optional[List[NormalizedCandle]]:
        if isinstance(htf_candles, dict):
            return htf_candles.get(tf)
        return htf_candles

    # Apply Custom Multi-HTF Rules if configured, else fallback to single higher_timeframe_filter
    if htf_rules:
        for rule in htf_rules:
            r_tf = str(rule.get("timeframe", "1h"))
            htf_ok, htf_diag = evaluate_htf_confirmation(
                side=candidate_side,
                entry_bar_time=candles[-1].time,
                entry_timeframe=entry_tf,
                htf_timeframe=r_tf,
                htf_candles=_pick_htf_bars(r_tf),
                params=params,
                custom_rule=rule,
            )
            if not htf_ok:
                snap["htf_status"] = 0.0
                return None, [], snap, f"Entry blocked by HTF filter ({htf_diag['status']}): {htf_diag['reason']}"
            candidate_satisfied.append(htf_diag["reason"])
        snap["htf_status"] = 1.0
    elif htf_tf:
        htf_ok, htf_diag = evaluate_htf_confirmation(
            side=candidate_side,
            entry_bar_time=candles[-1].time,
            entry_timeframe=entry_tf,
            htf_timeframe=htf_tf,
            htf_candles=_pick_htf_bars(htf_tf),
            params=params,
        )
        snap["htf_status"] = 1.0 if htf_ok else 0.0
        if not htf_ok:
            return None, [], snap, f"Entry blocked by HTF filter ({htf_diag['status']}): {htf_diag['reason']}"
        candidate_satisfied.append(htf_diag["reason"])

    joiner = f" {candidate_logic} "
    reason = f"{candidate_side} signal triggered: " + joiner.join(candidate_satisfied)
    return candidate_side, candidate_satisfied, snap, reason
