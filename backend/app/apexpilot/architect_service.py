"""Hybrid AI Strategy Architect Service (Gemini LLM + Deterministic NLP + DSL v2.0 Validation).

Never executes arbitrary code, never bypasses deterministic validation, and never
fabricates an AI response when an external LLM provider fails.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional
import httpx

from app.apexpilot.ai_parser import parse_strategy_prompt
from app.apexpilot.dsl_v2 import (
    DSLHigherTimeframeConfig,
    DSLTakeProfit,
    StrategyDSLv2,
    compile_dsl_to_v1_config,
    upcast_v1_to_dsl,
)
from app.apexpilot.rule_engine import TF_SECONDS
from app.apexpilot.validator import (
    detect_unsupported_concepts,
    validate_strategy_dsl,
)
from app.core.config import get_settings

logger = logging.getLogger(__name__)

SYMBOL_HINTS = {
    "gold mcx": "GOLD-MCX",
    "mcx gold": "GOLD-MCX",
    "silver mcx": "SILVER-MCX",
    "crude": "CRUDEOIL-MCX",
    "nifty50": "NIFTY50",
    "nifty": "NIFTY50",
    "banknifty": "BANKNIFTY",
    "sensex": "SENSEX",
    "reliance": "RELIANCE.NS",
    "tcs": "TCS.NS",
    "btc": "BTC-USD",
    "bitcoin": "BTC-USD",
    "eth": "ETH-USD",
    "ethereum": "ETH-USD",
    "sol": "SOL-USD",
    "eurusd": "EUR-USD",
    "eur-usd": "EUR-USD",
    "gbpusd": "GBP-USD",
    "usdinr": "USD-INR",
}


def extract_instruments_from_prompt(prompt: str, fallback: Optional[List[str]] = None) -> List[str]:
    low = (prompt or "").lower()
    found: List[str] = []
    for kw, sym in SYMBOL_HINTS.items():
        if kw in low and sym not in found:
            found.append(sym)
    return found or (fallback or ["BTC-USD"])


def extract_rr_multiple(prompt: str) -> Optional[float]:
    m = re.search(r"1\s*:\s*(\d+(?:\.\d+)?)\s*(?:risk[- ]?reward|r:r|rr)?", (prompt or "").lower())
    return float(m.group(1)) if m else None


def extract_timeframe_phrase(prompt: str) -> Optional[str]:
    low = (prompt or "").lower()
    m = re.search(r"\b(\d+)\s*[-\s]?(?:minute|min|m)\b", low)
    if m:
        candidate = f"{m.group(1)}m"
        if candidate in ("1m", "5m", "15m"):
            return candidate
    m_h = re.search(r"\b(\d+)\s*[-\s]?(?:hour|hr|h)\b", low)
    if m_h:
        candidate = f"{m_h.group(1)}h"
        if candidate in ("1h", "4h"):
            return candidate
    if "daily" in low or "1 day" in low or "1d" in low:
        return "1d"
    return None


def extract_htf_timeframes(prompt: str, entry_tf: str) -> List[str]:
    low = (prompt or "").lower()
    entry_sec = TF_SECONDS.get(entry_tf, 900)
    found: List[str] = []
    patterns = [
        (r"\b1\s*[-\s]?(?:hour|hr|h)\b", "1h"),
        (r"\b4\s*[-\s]?(?:hour|hr|h)\b", "4h"),
        (r"\b(?:1d|1\s*day|daily)\b", "1d"),
    ]
    for pat, tf in patterns:
        if re.search(pat, low) and TF_SECONDS.get(tf, 0) > entry_sec and tf not in found:
            found.append(tf)
    return found


async def _call_gemini_dsl(prompt: str, timeout_s: float, max_tokens: int, api_key: str, model: str) -> Dict[str, Any]:
    """Call Gemini REST API with 1 retry on transient failure. Never logs API key."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    system_instruction = (
        "You are a quantitative trading strategy architect. Convert the user's trading idea into "
        "a strict JSON object matching StrategyDSLv2 with keys: metadata, market_scope, indicators, "
        "entry, exit, position_sizing, risk_constraints, execution_preferences, unsupported_requests. "
        "execution_mode MUST be PAPER_TRADING. Never invent profitability claims. Return JSON only."
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": f"{system_instruction}\n\nRequest: {prompt}"}]}],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": max_tokens,
            "responseMimeType": "application/json",
        },
    }
    last_exc: Optional[Exception] = None
    for attempt in range(2):
        try:
            async with httpx.AsyncClient(timeout=timeout_s) as client:
                resp = await client.post(url, params={"key": api_key}, json=body)
                resp.raise_for_status()
                data = resp.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except Exception as exc:
            last_exc = exc
            logger.warning("Gemini Strategy Architect attempt %d failed: %s", attempt + 1, type(exc).__name__)
    raise RuntimeError(f"AI provider request failed: {type(last_exc).__name__}")


async def generate_strategy_architecture(
    prompt: str,
    strategy_name: Optional[str] = None,
    timeframe: Optional[str] = None,
    instruments: Optional[List[str]] = None,
    sl_pct: Optional[float] = None,
    tp_pct: Optional[float] = None,
    risk_per_trade_pct: Optional[float] = None,
) -> Dict[str, Any]:
    settings = get_settings()
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return {
            "status": "INVALID",
            "provider": "none",
            "prompt": prompt,
            "error": "Prompt cannot be empty.",
        }

    detected_instruments = instruments or extract_instruments_from_prompt(clean_prompt)
    unsupported = detect_unsupported_concepts(clean_prompt)

    # If external Gemini key is configured, attempt structured LLM generation
    if settings.GEMINI_API_KEY:
        try:
            raw_json = await _call_gemini_dsl(
                clean_prompt,
                timeout_s=settings.AI_TIMEOUT_SECONDS,
                max_tokens=settings.AI_MAX_TOKENS,
                api_key=settings.GEMINI_API_KEY,
                model=settings.GEMINI_MODEL,
            )
            dsl = StrategyDSLv2.model_validate(raw_json)
            if unsupported:
                dsl.unsupported_requests = list(dict.fromkeys(dsl.unsupported_requests + unsupported))
            validation = validate_strategy_dsl(dsl)
            compiled = compile_dsl_to_v1_config(dsl)
            return {
                "status": validation.status,
                "provider": f"gemini:{settings.GEMINI_MODEL}",
                "prompt": clean_prompt,
                "dsl": dsl.model_dump(),
                "compiled_config": compiled,
                "validation": validation.model_dump(),
                "missing_fields": [],
                "clarifying_questions": [],
                "unsupported_requests": dsl.unsupported_requests,
                "explanation_en": dsl.metadata.description or f"Generated DSL v2.0 for {dsl.metadata.name}.",
                "explanation_hi": "",
            }
        except Exception as exc:
            # Never fabricate an AI response on provider/malformed failure
            return {
                "status": "PROVIDER_ERROR",
                "provider": f"gemini:{settings.GEMINI_MODEL}",
                "prompt": clean_prompt,
                "error": str(exc),
                "dsl": None,
                "compiled_config": None,
                "validation": None,
            }

    # Deterministic local NLP fallback when no external LLM key is configured
    inferred_tf = timeframe or extract_timeframe_phrase(clean_prompt)
    parsed = parse_strategy_prompt(
        prompt=clean_prompt,
        strategy_name=strategy_name,
        timeframe_override=inferred_tf,
        sl_pct_override=sl_pct,
        tp_pct_override=tp_pct,
        risk_pct_override=risk_per_trade_pct,
    )
    cfg = dict(parsed["config"])
    missing = list(parsed["missing_fields"])
    rr_mult = extract_rr_multiple(clean_prompt)
    htf_list = extract_htf_timeframes(clean_prompt, cfg.get("timeframe", "15m"))
    dsl = upcast_v1_to_dsl(
        name=parsed["name"],
        config=cfg,
        description=parsed["explanation_en"],
        instruments=detected_instruments,
        unsupported_requests=unsupported,
    )
    if htf_list:
        dsl.market_scope.higher_timeframe_filter = htf_list[0]
        dsl.market_scope.htf_rules = [
            DSLHigherTimeframeConfig(timeframe=tf, logic="AND") for tf in htf_list
        ]
        cfg = compile_dsl_to_v1_config(dsl)
    if rr_mult and tp_pct is None:
        dsl.exit.take_profit = DSLTakeProfit(type="RR_MULTIPLE", value=rr_mult)
        cfg = compile_dsl_to_v1_config(dsl)
        if "take_profit" in missing:
            missing.remove("take_profit")

    validation = validate_strategy_dsl(dsl, missing_fields=missing)
    dsl.lifecycle.status = "VALIDATED" if validation.is_valid else "DRAFT"

    return {
        "status": validation.status,
        "provider": "deterministic_local",
        "prompt": clean_prompt,
        "dsl": dsl.model_dump(),
        "compiled_config": cfg,
        "validation": validation.model_dump(),
        "missing_fields": missing,
        "clarifying_questions": parsed["clarifying_questions"],
        "unsupported_requests": dsl.unsupported_requests,
        "explanation_en": parsed["explanation_en"],
        "explanation_hi": parsed["explanation_hi"],
    }
