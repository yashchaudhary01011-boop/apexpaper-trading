import asyncio
import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.apexpilot.ai_parser import parse_strategy_prompt
from app.apexpilot.architect_service import generate_strategy_architecture
from app.apexpilot.assistant import answer_bot_question
from app.apexpilot.backtest_analytics import run_monte_carlo, run_parameter_sensitivity
from app.apexpilot.backtester import _get_backtest_candles, _simulate_candles_slice, run_backtest
from app.apexpilot.bot_runner import (
    DEFAULT_RISK_CONFIG,
    bot_runner,
    check_pair_compatibility,
    emit_notification,
)
from app.apexpilot.dsl_v2 import StrategyDSLv2, compile_dsl_to_v1_config, upcast_v1_to_dsl
from app.apexpilot.graph_compiler import VisualGraph, compile_graph_to_dsl
from app.apexpilot.prebuilt import PREBUILT_STRATEGIES
from app.apexpilot.rule_engine import compute_strategy_dna, evaluate_strategy_on_candles
from app.apexpilot.validator import validate_strategy_dsl
from app.core.database import get_db
from app.core.rate_limit import rate_limit_orders
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.apexpilot import (
    BacktestRun,
    BotNotification,
    BotSignal,
    Strategy,
    StrategyApproval,
    StrategyVersion,
    TradingBot,
)
from app.models.position import Position
from app.models.trade import Trade
from app.models.user import User

router = APIRouter(prefix="/api/apexpilot", tags=["apexpilot"])


class ParseStrategyReq(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    strategy_name: Optional[str] = Field(default=None, max_length=120)
    timeframe: Optional[str] = None
    sl_pct: Optional[float] = Field(default=None, gt=0, le=50)
    tp_pct: Optional[float] = Field(default=None, gt=0, le=200)
    risk_per_trade_pct: Optional[float] = Field(default=None, gt=0, le=25)


class ArchitectReq(BaseModel):
    prompt: str = Field(min_length=3, max_length=4000)
    strategy_name: Optional[str] = Field(default=None, max_length=120)
    timeframe: Optional[str] = None
    instruments: Optional[List[str]] = None
    sl_pct: Optional[float] = Field(default=None, gt=0, le=50)
    tp_pct: Optional[float] = Field(default=None, gt=0, le=200)
    risk_per_trade_pct: Optional[float] = Field(default=None, gt=0, le=25)


class ValidateStrategyReq(BaseModel):
    dsl: Optional[Dict[str, Any]] = None
    config: Optional[Dict[str, Any]] = None
    name: str = "Validation Draft"
    instruments: Optional[List[str]] = None


class ApproveStrategyReq(BaseModel):
    note: str = Field(default="Approved by user for backtesting", max_length=255)


class PreviewSignalReq(BaseModel):
    strategy_id: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    symbol: str = "BTC-USD"
    timeframe: Optional[str] = None


class CreateStrategyReq(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    source_prompt: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    dsl: Optional[Dict[str, Any]] = None
    visual_graph: Optional[Dict[str, Any]] = None
    author_mode: str = "AI_ARCHITECT"
    explanation_en: str = ""
    explanation_hi: str = ""
    is_prebuilt_clone: bool = False
    auto_create_bot: bool = True
    account_id: Optional[str] = None
    symbols: List[str] = Field(default_factory=lambda: ["BTC-USD"])
    pairs_mode: Literal["SPECIFIC", "ALL_COMPATIBLE"] = "SPECIFIC"


class UpdateStrategyReq(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    dsl: Optional[Dict[str, Any]] = None
    visual_graph: Optional[Dict[str, Any]] = None
    change_note: str = "Updated parameters"


class BacktestReq(BaseModel):
    strategy_id: str
    strategy_version: Optional[int] = None
    symbols: List[str] = Field(default_factory=lambda: ["BTC-USD"])
    timeframe: Optional[str] = None
    initial_capital: float = Field(default=100000.0, gt=100)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=25)
    leverage: float = Field(default=1.0, ge=1.0, le=50.0)
    spread_bps: float = Field(default=2.0, ge=0, le=100)
    commission_bps: float = Field(default=5.0, ge=0, le=100)
    slippage_bps: float = Field(default=1.5, ge=0, le=100)
    lookback_days: int = Field(default=365, ge=7, le=365)
    direction_override: Optional[Literal["BOTH", "LONG", "SHORT"]] = None
    async_mode: bool = False


class MonteCarloReq(BaseModel):
    simulations: int = Field(default=500, ge=50, le=2000)
    seed: int = 42
    ruin_drawdown_pct: float = Field(default=25.0, gt=1.0, le=100.0)
    method: Literal["bootstrap", "reshuffle"] = "bootstrap"


class SensitivityReq(BaseModel):
    symbol: Optional[str] = None
    sl_values: List[float] = Field(default_factory=lambda: [1.0, 1.5, 2.0])
    tp_values: List[float] = Field(default_factory=lambda: [2.0, 3.0, 4.0])


class CompareBacktestsReq(BaseModel):
    backtest_ids: List[str] = Field(min_length=2, max_length=6)


class CreateBotReq(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    account_id: str
    strategy_id: str
    pairs_mode: Literal["SPECIFIC", "ALL_COMPATIBLE"] = "SPECIFIC"
    symbols: List[str] = Field(default_factory=lambda: ["BTC-USD"])
    timeframe: Optional[str] = None
    risk_config: Optional[Dict[str, Any]] = None
    per_pair_overrides: Optional[Dict[str, Any]] = None
    enable_immediately: bool = False


VALID_BOT_TIMEFRAMES = {"1m", "5m", "15m", "1h", "4h", "1d"}


class UpdateBotReq(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    strategy_id: Optional[str] = None
    pairs_mode: Optional[Literal["SPECIFIC", "ALL_COMPATIBLE"]] = None
    symbols: Optional[List[str]] = None
    timeframe: Optional[str] = None
    risk_config: Optional[Dict[str, Any]] = None
    per_pair_overrides: Optional[Dict[str, Any]] = None


class BotActionReq(BaseModel):
    action: Literal[
        "enable", "pause", "resume", "stop", "duplicate", "start",
        "ENABLE", "PAUSE", "RESUME", "STOP", "DUPLICATE", "START",
    ]


class AssistantReq(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


def _serialize_strategy(s: Strategy) -> Dict[str, Any]:
    cfg = json.loads(s.config_json)
    dsl_obj = json.loads(s.dsl_json) if getattr(s, "dsl_json", None) else upcast_v1_to_dsl(
        name=s.name,
        config=cfg,
        description=s.description,
        version=s.version,
        status=getattr(s, "approval_status", "DRAFT") or "DRAFT",
    ).model_dump()
    return {
        "id": s.id,
        "user_id": s.user_id,
        "name": s.name,
        "description": s.description,
        "source_prompt": s.source_prompt,
        "dna_hash": s.dna_hash,
        "version": s.version,
        "dsl_version": getattr(s, "dsl_version", "2.0") or "2.0",
        "author_mode": getattr(s, "author_mode", "AI_ARCHITECT") or "AI_ARCHITECT",
        "approval_status": getattr(s, "approval_status", "DRAFT") or "DRAFT",
        "approved_version": getattr(s, "approved_version", None),
        "config": cfg,
        "dsl": dsl_obj,
        "visual_graph": json.loads(s.visual_graph_json) if getattr(s, "visual_graph_json", None) else None,
        "explanation_en": s.explanation_en,
        "explanation_hi": s.explanation_hi,
        "is_prebuilt_clone": s.is_prebuilt_clone,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
    }


def _serialize_bot(b: TradingBot, strategy_name: str = "") -> Dict[str, Any]:
    return {
        "id": b.id,
        "user_id": b.user_id,
        "account_id": b.account_id,
        "strategy_id": b.strategy_id,
        "strategy_name": strategy_name,
        "strategy_version": b.strategy_version,
        "name": b.name,
        "status": b.status,
        "pairs_mode": b.pairs_mode,
        "symbols": json.loads(b.symbols_json),
        "per_pair_overrides": json.loads(b.per_pair_overrides_json or "{}"),
        "timeframe": b.timeframe,
        "risk_config": json.loads(b.risk_config_json),
        "stats": json.loads(b.stats_json),
        "halt_reason": b.halt_reason,
        "created_at": b.created_at,
        "updated_at": b.updated_at,
    }


@router.get("/prebuilt")
async def list_prebuilt_strategies():
    return PREBUILT_STRATEGIES


@router.post("/ai/parse")
async def ai_parse_strategy(payload: ParseStrategyReq, user: User = Depends(get_current_user)):
    return parse_strategy_prompt(
        prompt=payload.prompt,
        strategy_name=payload.strategy_name,
        timeframe_override=payload.timeframe,
        sl_pct_override=payload.sl_pct,
        tp_pct_override=payload.tp_pct,
        risk_pct_override=payload.risk_per_trade_pct,
    )


@router.post("/ai/architect", dependencies=[Depends(rate_limit_orders)])
async def ai_architect_strategy(payload: ArchitectReq, user: User = Depends(get_current_user)):
    return await generate_strategy_architecture(
        prompt=payload.prompt,
        strategy_name=payload.strategy_name,
        timeframe=payload.timeframe,
        instruments=payload.instruments,
        sl_pct=payload.sl_pct,
        tp_pct=payload.tp_pct,
        risk_per_trade_pct=payload.risk_per_trade_pct,
    )


@router.post("/strategies/validate")
async def validate_strategy_endpoint(
    payload: ValidateStrategyReq,
    user: User = Depends(get_current_user),
):
    try:
        if payload.dsl:
            dsl = StrategyDSLv2.model_validate(payload.dsl)
        elif payload.config:
            dsl = upcast_v1_to_dsl(
                name=payload.name,
                config=payload.config,
                instruments=payload.instruments,
            )
        else:
            raise HTTPException(status_code=422, detail="Either dsl or config must be provided.")
    except HTTPException:
        raise
    except Exception as exc:
        return {
            "status": "INVALID",
            "is_valid": False,
            "errors": [
                {
                    "field": "dsl",
                    "code": "SCHEMA_VALIDATION_ERROR",
                    "explanation": str(exc),
                    "suggested_correction": "Fix Strategy DSL v2.0 schema fields.",
                }
            ],
            "warnings": [],
        }
    return validate_strategy_dsl(dsl).model_dump()


@router.post("/strategies/graph-to-dsl")
async def graph_to_dsl_endpoint(
    payload: Dict[str, Any],
    user: User = Depends(get_current_user),
):
    graph = VisualGraph.model_validate(payload)
    dsl, validation = compile_graph_to_dsl(graph)
    return {
        "dsl": dsl.model_dump(),
        "compiled_config": compile_dsl_to_v1_config(dsl),
        "validation": validation,
    }


@router.post("/strategies/preview-signal")
async def preview_strategy_signal(
    payload: PreviewSignalReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cfg: Optional[Dict[str, Any]] = payload.config
    if payload.strategy_id:
        res = await db.execute(
            select(Strategy).where(Strategy.id == payload.strategy_id, Strategy.user_id == user.id)
        )
        strat = res.scalar_one_or_none()
        if not strat:
            raise HTTPException(status_code=404, detail="Strategy not found")
        cfg = json.loads(strat.config_json)
    if not cfg:
        raise HTTPException(status_code=422, detail="Either strategy_id or config is required.")

    tf = payload.timeframe or str(cfg.get("timeframe", "15m"))
    candles = await market_data_manager.get_candles(payload.symbol, tf, 220)
    htf_rules = cfg.get("htf_rules") or []
    htf_tf = cfg.get("higher_timeframe_filter")
    htf_tfs = list({r.get("timeframe") for r in htf_rules if r.get("timeframe")}) if htf_rules else ([htf_tf] if htf_tf else [])
    if len(htf_tfs) > 1:
        htf_candles: Any = {
            tf_i: await market_data_manager.get_candles(payload.symbol, tf_i, 220)
            for tf_i in htf_tfs
        }
    elif len(htf_tfs) == 1:
        htf_candles = await market_data_manager.get_candles(payload.symbol, htf_tfs[0], 220)
    else:
        htf_candles = None
    sig, satisfied, snap, reason = evaluate_strategy_on_candles(cfg, candles, htf_candles=htf_candles)
    return {
        "symbol": payload.symbol,
        "timeframe": tf,
        "higher_timeframe_filter": htf_tf,
        "htf_rules": htf_rules,
        "signal": sig,
        "satisfied_conditions": satisfied,
        "htf_status": "CONFIRMED" if snap.get("htf_status") == 1.0 else ("REJECTED" if (htf_tf or htf_rules) and "htf_status" in snap else "NOT_CONFIGURED"),
        "reason": reason,
        "snapshot": snap,
    }


@router.get("/strategies")
async def list_strategies(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Strategy).where(Strategy.user_id == user.id).order_by(Strategy.updated_at.desc())
    )
    return [_serialize_strategy(s) for s in res.scalars().all()]


@router.get("/strategies/{strategy_id}")
async def get_strategy(
    strategy_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id))
    strat = res.scalar_one_or_none()
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return _serialize_strategy(strat)


@router.post("/strategies")
async def create_strategy(
    payload: CreateStrategyReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.dsl:
        dsl = StrategyDSLv2.model_validate(payload.dsl)
        compiled_cfg = compile_dsl_to_v1_config(dsl)
    elif payload.visual_graph:
        graph = VisualGraph.model_validate(payload.visual_graph)
        dsl, _ = compile_graph_to_dsl(graph)
        compiled_cfg = compile_dsl_to_v1_config(dsl)
    elif payload.config:
        compiled_cfg = payload.config
        dsl = upcast_v1_to_dsl(
            name=payload.name,
            config=compiled_cfg,
            description=payload.description,
            instruments=payload.symbols,
        )
    else:
        raise HTTPException(status_code=422, detail="Either config, dsl, or visual_graph is required.")

    validation = validate_strategy_dsl(dsl)
    initial_status = "VALIDATED" if validation.is_valid else "DRAFT"
    dsl.lifecycle.status = initial_status

    dna = compute_strategy_dna(compiled_cfg)
    strat = Strategy(
        user_id=user.id,
        name=payload.name,
        description=payload.description,
        source_prompt=payload.source_prompt,
        dna_hash=dna,
        version=1,
        dsl_version="2.0",
        author_mode=payload.author_mode,
        approval_status=initial_status,
        config_json=json.dumps(compiled_cfg),
        dsl_json=json.dumps(dsl.model_dump()),
        visual_graph_json=json.dumps(payload.visual_graph) if payload.visual_graph else None,
        explanation_en=payload.explanation_en,
        explanation_hi=payload.explanation_hi,
        is_prebuilt_clone=payload.is_prebuilt_clone,
    )
    db.add(strat)
    await db.flush()

    db.add(
        StrategyVersion(
            strategy_id=strat.id,
            version=1,
            dna_hash=dna,
            approval_status=initial_status,
            config_json=strat.config_json,
            dsl_json=strat.dsl_json,
            visual_graph_json=strat.visual_graph_json,
            change_note="Initial strategy draft",
        )
    )

    created_bot = None
    if payload.auto_create_bot:
        acc_id = payload.account_id
        if not acc_id:
            acc_res = await db.execute(
                select(TradingAccount).where(TradingAccount.user_id == user.id).order_by(TradingAccount.created_at)
            )
            acc = acc_res.scalars().first()
            acc_id = acc.id if acc else None
        if acc_id:
            bot = TradingBot(
                user_id=user.id,
                account_id=acc_id,
                strategy_id=strat.id,
                strategy_version=1,
                name=f"{strat.name} Bot",
                status="PAUSED",
                pairs_mode=payload.pairs_mode,
                symbols_json=json.dumps(payload.symbols or ["BTC-USD"]),
                timeframe=str(compiled_cfg.get("timeframe", "15m")),
                risk_config_json=json.dumps({
                    **DEFAULT_RISK_CONFIG,
                    "risk_per_trade_pct": float(compiled_cfg.get("risk_per_trade_pct", 1.0)),
                }),
                stats_json=json.dumps({"signals_count": 0, "trades_count": 0, "wins": 0, "net_pnl": 0.0, "daily_trades_today": 0}),
            )
            db.add(bot)
            await db.flush()
            created_bot = _serialize_bot(bot, strat.name)

    await db.commit()
    await db.refresh(strat)
    return {"strategy": _serialize_strategy(strat), "bot": created_bot}


@router.patch("/strategies/{strategy_id}")
async def update_strategy(
    strategy_id: str,
    payload: UpdateStrategyReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id))
    strat = res.scalar_one_or_none()
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")

    if payload.name:
        strat.name = payload.name
    if payload.description is not None:
        strat.description = payload.description

    if payload.dsl:
        dsl = StrategyDSLv2.model_validate(payload.dsl)
        compiled_cfg = compile_dsl_to_v1_config(dsl)
    elif payload.visual_graph:
        graph = VisualGraph.model_validate(payload.visual_graph)
        dsl, _ = compile_graph_to_dsl(graph)
        compiled_cfg = compile_dsl_to_v1_config(dsl)
    elif payload.config:
        compiled_cfg = payload.config
        dsl = upcast_v1_to_dsl(
            name=strat.name,
            config=compiled_cfg,
            description=strat.description,
            version=strat.version + 1,
        )
    else:
        raise HTTPException(status_code=422, detail="Either config, dsl, or visual_graph must be provided.")

    validation = validate_strategy_dsl(dsl)
    next_status = "VALIDATED" if validation.is_valid else "DRAFT"

    strat.version += 1
    strat.approval_status = next_status
    strat.dna_hash = compute_strategy_dna(compiled_cfg)
    strat.config_json = json.dumps(compiled_cfg)
    dsl.lifecycle.version = strat.version
    dsl.lifecycle.status = next_status
    strat.dsl_json = json.dumps(dsl.model_dump())
    if payload.visual_graph is not None:
        strat.visual_graph_json = json.dumps(payload.visual_graph)

    db.add(
        StrategyVersion(
            strategy_id=strat.id,
            version=strat.version,
            dna_hash=strat.dna_hash,
            approval_status=next_status,
            config_json=strat.config_json,
            dsl_json=strat.dsl_json,
            visual_graph_json=strat.visual_graph_json,
            change_note=payload.change_note,
        )
    )
    await db.commit()
    await db.refresh(strat)
    return _serialize_strategy(strat)


@router.post("/strategies/{strategy_id}/approve")
async def approve_strategy(
    strategy_id: str,
    payload: ApproveStrategyReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id))
    strat = res.scalar_one_or_none()
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")

    dsl = (
        StrategyDSLv2.model_validate(json.loads(strat.dsl_json))
        if getattr(strat, "dsl_json", None)
        else upcast_v1_to_dsl(strat.name, json.loads(strat.config_json), strat.description, strat.version)
    )
    validation = validate_strategy_dsl(dsl)
    if not validation.is_valid:
        raise HTTPException(
            status_code=422,
            detail={"message": "Strategy failed deterministic validation and cannot be approved.", "validation": validation.model_dump()},
        )

    strat.approval_status = "APPROVED"
    strat.approved_version = strat.version
    dsl.lifecycle.status = "APPROVED"
    strat.dsl_json = json.dumps(dsl.model_dump())

    db.add(
        StrategyApproval(
            strategy_id=strat.id,
            version=strat.version,
            user_id=user.id,
            status="APPROVED",
            dna_hash=strat.dna_hash,
            note=payload.note,
        )
    )
    await db.execute(
        update(StrategyVersion)
        .where(StrategyVersion.strategy_id == strat.id, StrategyVersion.version == strat.version)
        .values(approval_status="APPROVED", dsl_json=strat.dsl_json)
    )
    await db.commit()
    await db.refresh(strat)
    return {
        "strategy": _serialize_strategy(strat),
        "validation": validation.model_dump(),
        "ready_for_backtest": True,
    }


@router.get("/strategies/{strategy_id}/versions")
async def get_strategy_versions(
    strategy_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s_res = await db.execute(select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id))
    if not s_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Strategy not found")
    res = await db.execute(
        select(StrategyVersion)
        .where(StrategyVersion.strategy_id == strategy_id)
        .order_by(StrategyVersion.version.desc())
    )
    return [
        {
            "id": v.id,
            "version": v.version,
            "dna_hash": v.dna_hash,
            "config": json.loads(v.config_json),
            "change_note": v.change_note,
            "created_at": v.created_at,
        }
        for v in res.scalars().all()
    ]


_ACTIVE_BACKTEST_TASKS: Dict[str, asyncio.Task] = {}


async def _run_async_backtest_job(
    run_id: str,
    cfg: Dict[str, Any],
    payload: BacktestReq,
    tf: str,
) -> None:
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        res = await db.execute(select(BacktestRun).where(BacktestRun.id == run_id))
        run = res.scalar_one_or_none()
        if not run or run.status == "CANCELLED":
            return
        run.status = "RUNNING"
        run.progress_pct = 20
        await db.commit()
        try:
            result = await asyncio.wait_for(
                run_backtest(
                    config=cfg,
                    symbols=payload.symbols,
                    timeframe=tf,
                    initial_capital=payload.initial_capital,
                    risk_per_trade_pct=payload.risk_per_trade_pct,
                    leverage=payload.leverage,
                    spread_bps=payload.spread_bps,
                    commission_bps=payload.commission_bps,
                    slippage_bps=payload.slippage_bps,
                    lookback_days=payload.lookback_days,
                ),
                timeout=90.0,
            )
            await db.refresh(run)
            if run.status == "CANCELLED":
                return
            run.status = "COMPLETED"
            run.progress_pct = 100
            run.metrics_json = json.dumps(result["metrics"])
            run.robustness_json = json.dumps(result["robustness"])
            run.equity_curve_json = json.dumps(result["equity_curve"])
            run.trades_json = json.dumps(result["trades"])
            run.data_coverage_json = json.dumps(result.get("data_coverage", {}))
            run.analytics_json = json.dumps(result.get("analytics", {}))
            await db.commit()
        except asyncio.CancelledError:
            run.status = "CANCELLED"
            await db.commit()
        except Exception as exc:
            run.status = "FAILED"
            run.error_message = str(exc)
            await db.commit()
        finally:
            _ACTIVE_BACKTEST_TASKS.pop(run_id, None)


@router.post("/backtest")
async def execute_backtest(
    payload: BacktestReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(Strategy).where(Strategy.id == payload.strategy_id, Strategy.user_id == user.id))
    strat = res.scalar_one_or_none()
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")

    target_version = payload.strategy_version or strat.version
    if payload.strategy_version is not None and payload.strategy_version != strat.version:
        ver_res = await db.execute(
            select(StrategyVersion).where(
                StrategyVersion.strategy_id == strat.id,
                StrategyVersion.version == payload.strategy_version,
            )
        )
        ver_obj = ver_res.scalar_one_or_none()
        if not ver_obj:
            raise HTTPException(status_code=404, detail="Strategy version not found")
        cfg = json.loads(ver_obj.config_json)
    else:
        cfg = json.loads(strat.config_json)

    if payload.direction_override:
        cfg = {**cfg, "direction": payload.direction_override}
    tf = payload.timeframe or str(cfg.get("timeframe", "15m"))

    if payload.async_mode:
        dup_res = await db.execute(
            select(BacktestRun).where(
                BacktestRun.user_id == user.id,
                BacktestRun.strategy_id == strat.id,
                BacktestRun.status.in_(["QUEUED", "RUNNING"]),
            )
        )
        if dup_res.scalars().first():
            raise HTTPException(
                status_code=409,
                detail="A backtest job for this strategy is already queued or running.",
            )
        run = BacktestRun(
            user_id=user.id,
            strategy_id=strat.id,
            strategy_version=target_version,
            timeframe=tf,
            symbols_json=json.dumps(payload.symbols),
            params_json=json.dumps(payload.model_dump()),
            metrics_json="{}",
            robustness_json="{}",
            equity_curve_json="[]",
            trades_json="[]",
            status="QUEUED",
            progress_pct=5,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        task = asyncio.create_task(_run_async_backtest_job(run.id, cfg, payload, tf))
        _ACTIVE_BACKTEST_TASKS[run.id] = task
        return {
            "id": run.id,
            "strategy_id": strat.id,
            "strategy_version": target_version,
            "timeframe": tf,
            "symbols": payload.symbols,
            "status": run.status,
            "progress_pct": run.progress_pct,
        }

    result = await run_backtest(
        config=cfg,
        symbols=payload.symbols,
        timeframe=tf,
        initial_capital=payload.initial_capital,
        risk_per_trade_pct=payload.risk_per_trade_pct,
        leverage=payload.leverage,
        spread_bps=payload.spread_bps,
        commission_bps=payload.commission_bps,
        slippage_bps=payload.slippage_bps,
        lookback_days=payload.lookback_days,
    )

    run = BacktestRun(
        user_id=user.id,
        strategy_id=strat.id,
        strategy_version=target_version,
        timeframe=tf,
        symbols_json=json.dumps(payload.symbols),
        params_json=json.dumps(payload.model_dump()),
        metrics_json=json.dumps(result["metrics"]),
        robustness_json=json.dumps(result["robustness"]),
        equity_curve_json=json.dumps(result["equity_curve"]),
        trades_json=json.dumps(result["trades"]),
        status="COMPLETED",
        progress_pct=100,
        data_coverage_json=json.dumps(result.get("data_coverage", {})),
        analytics_json=json.dumps(result.get("analytics", {})),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return {
        "id": run.id,
        "strategy_id": strat.id,
        "strategy_version": target_version,
        "timeframe": tf,
        "symbols": payload.symbols,
        "status": run.status,
        "progress_pct": run.progress_pct,
        **result,
    }


def _serialize_backtest(r: BacktestRun) -> Dict[str, Any]:
    return {
        "id": r.id,
        "strategy_id": r.strategy_id,
        "strategy_version": r.strategy_version,
        "timeframe": r.timeframe,
        "symbols": json.loads(r.symbols_json),
        "params": json.loads(r.params_json or "{}"),
        "status": getattr(r, "status", "COMPLETED") or "COMPLETED",
        "progress_pct": getattr(r, "progress_pct", 100),
        "error_message": getattr(r, "error_message", None),
        "data_coverage": json.loads(r.data_coverage_json) if getattr(r, "data_coverage_json", None) else None,
        "analytics": json.loads(r.analytics_json) if getattr(r, "analytics_json", None) else None,
        "metrics": json.loads(r.metrics_json or "{}"),
        "robustness": json.loads(r.robustness_json or "{}"),
        "equity_curve": json.loads(r.equity_curve_json or "[]"),
        "trades": json.loads(r.trades_json or "[]"),
        "created_at": r.created_at,
    }


@router.get("/backtests")
async def list_backtests(
    strategy_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(BacktestRun).where(BacktestRun.user_id == user.id).order_by(BacktestRun.created_at.desc()).limit(25)
    if strategy_id:
        q = q.where(BacktestRun.strategy_id == strategy_id)
    res = await db.execute(q)
    return [_serialize_backtest(r) for r in res.scalars().all()]


@router.get("/backtests/{backtest_id}")
async def get_backtest_detail(
    backtest_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BacktestRun).where(BacktestRun.id == backtest_id, BacktestRun.user_id == user.id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Backtest not found")
    return _serialize_backtest(run)


@router.get("/backtests/{backtest_id}/trades")
async def get_backtest_trades(
    backtest_id: str,
    direction: Optional[str] = None,
    outcome: Optional[Literal["WIN", "LOSS"]] = None,
    close_reason: Optional[str] = None,
    search: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BacktestRun).where(BacktestRun.id == backtest_id, BacktestRun.user_id == user.id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Backtest not found")
    trades = json.loads(run.trades_json or "[]")
    out = []
    for idx, t in enumerate(trades):
        t_dir = t.get("side", "")
        if direction and t_dir != direction.upper():
            continue
        if outcome == "WIN" and t.get("net_pnl", 0) <= 0:
            continue
        if outcome == "LOSS" and t.get("net_pnl", 0) > 0:
            continue
        if close_reason and t.get("close_reason") != close_reason:
            continue
        if search:
            q = search.lower()
            if q not in str(t.get("symbol", "")).lower() and q not in str(t.get("reason", "")).lower():
                continue
        out.append({"trade_id": f"{backtest_id[:8]}-{idx + 1}", "strategy_version": run.strategy_version, **t})
    return out


@router.get("/backtests/{backtest_id}/export-csv")
async def export_backtest_csv(
    backtest_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BacktestRun).where(BacktestRun.id == backtest_id, BacktestRun.user_id == user.id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Backtest not found")
    trades = json.loads(run.trades_json or "[]")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["trade_id", "strategy_version", "symbol", "side", "qty", "entry_price", "exit_price", "entry_time", "exit_time", "net_pnl", "fees", "r_multiple", "close_reason", "reason"])
    for idx, t in enumerate(trades):
        writer.writerow([
            f"{backtest_id[:8]}-{idx + 1}",
            run.strategy_version,
            t.get("symbol"),
            t.get("side"),
            t.get("qty"),
            t.get("entry_price"),
            t.get("exit_price"),
            t.get("entry_time"),
            t.get("exit_time"),
            t.get("net_pnl"),
            t.get("fees", 0),
            t.get("r_multiple"),
            t.get("close_reason"),
            t.get("reason"),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="apexpaper_backtest_{backtest_id[:8]}.csv"'},
    )


@router.post("/backtests/{backtest_id}/monte-carlo")
async def run_backtest_monte_carlo(
    backtest_id: str,
    payload: MonteCarloReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BacktestRun).where(BacktestRun.id == backtest_id, BacktestRun.user_id == user.id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Backtest not found")
    params = json.loads(run.params_json or "{}")
    trades = json.loads(run.trades_json or "[]")
    mc = run_monte_carlo(
        trades=trades,
        initial_capital=float(params.get("initial_capital", 100000.0)),
        simulations=payload.simulations,
        seed=payload.seed,
        ruin_drawdown_pct=payload.ruin_drawdown_pct,
        method=payload.method,
    )
    analytics = json.loads(run.analytics_json or "{}")
    analytics["monte_carlo"] = mc
    run.analytics_json = json.dumps(analytics)
    await db.commit()
    return mc


@router.post("/backtests/{backtest_id}/sensitivity")
async def run_backtest_sensitivity(
    backtest_id: str,
    payload: SensitivityReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BacktestRun).where(BacktestRun.id == backtest_id, BacktestRun.user_id == user.id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Backtest not found")
    s_res = await db.execute(select(Strategy).where(Strategy.id == run.strategy_id, Strategy.user_id == user.id))
    strat = s_res.scalar_one_or_none()
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    cfg = json.loads(strat.config_json)
    params = json.loads(run.params_json or "{}")
    symbols = json.loads(run.symbols_json)
    sym = payload.symbol or (symbols[0] if symbols else "BTC-USD")
    lookback = int(params.get("lookback_days", 365))
    candles, _ = await _get_backtest_candles(sym, run.timeframe, lookback)
    htf_rules = cfg.get("htf_rules") or []
    htf_tf = cfg.get("higher_timeframe_filter")
    htf_tfs = list({r.get("timeframe") for r in htf_rules if r.get("timeframe")}) if htf_rules else ([htf_tf] if htf_tf else [])
    htf_candles: Optional[Any] = None
    if len(htf_tfs) > 1:
        htf_candles = {tf_i: (await _get_backtest_candles(sym, tf_i, lookback))[0] for tf_i in htf_tfs}
    elif len(htf_tfs) == 1:
        htf_candles, _ = await _get_backtest_candles(sym, htf_tfs[0], lookback)

    from app.apexpilot.backtester import _slice_htf_for_window
    sens = run_parameter_sensitivity(
        simulate_fn=lambda c_cfg, c_bars: _simulate_candles_slice(
            c_cfg,
            sym,
            c_bars,
            float(params.get("initial_capital", 100000.0)),
            float(params.get("risk_per_trade_pct", 1.0)),
            float(params.get("leverage", 1.0)),
            float(params.get("spread_bps", 2.0)),
            float(params.get("commission_bps", 5.0)),
            float(params.get("slippage_bps", 1.5)),
            htf_candles=_slice_htf_for_window(htf_candles, c_bars, run.timeframe, htf_tf) if htf_tfs else None,
        ),
        base_config=cfg,
        candles=candles,
        sl_values=payload.sl_values,
        tp_values=payload.tp_values,
    )
    analytics = json.loads(run.analytics_json or "{}")
    analytics["sensitivity"] = sens
    run.analytics_json = json.dumps(analytics)
    await db.commit()
    return sens


@router.post("/backtests/{backtest_id}/cancel")
async def cancel_backtest_job(
    backtest_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(BacktestRun).where(BacktestRun.id == backtest_id, BacktestRun.user_id == user.id))
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Backtest not found")
    if run.status in ("QUEUED", "RUNNING"):
        run.status = "CANCELLED"
        await db.commit()
        task = _ACTIVE_BACKTEST_TASKS.get(run.id)
        if task and not task.done():
            task.cancel()
    return {"id": run.id, "status": run.status}


@router.post("/backtests/compare")
async def compare_backtests(
    payload: CompareBacktestsReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(
        select(BacktestRun).where(BacktestRun.id.in_(payload.backtest_ids), BacktestRun.user_id == user.id)
    )
    runs = list(res.scalars().all())
    if len(runs) < 2:
        raise HTTPException(status_code=404, detail="Need at least 2 owned backtest runs to compare.")
    items = [_serialize_backtest(r) for r in runs]
    capitals = {i["params"].get("initial_capital") for i in items}
    spreads = {i["params"].get("spread_bps") for i in items}
    commissions = {i["params"].get("commission_bps") for i in items}
    slippages = {i["params"].get("slippage_bps") for i in items}
    leverages = {i["params"].get("leverage") for i in items}
    timeframes = {i.get("timeframe") for i in items}
    symbol_sets = {tuple(sorted(i.get("symbols") or [])) for i in items}
    diff_warnings = []
    if len(capitals) > 1 or len(spreads) > 1 or len(commissions) > 1 or len(slippages) > 1 or len(leverages) > 1:
        diff_warnings.append("Compared runs have different execution assumptions (capital, leverage, spread, fee, or slippage).")
    if len(timeframes) > 1 or len(symbol_sets) > 1:
        diff_warnings.append("Compared runs use different symbols or timeframes; metrics are not directly apples-to-apples.")
    return {"runs": items, "assumption_warnings": diff_warnings}


@router.get("/pairs/compatibility")
async def pairs_compatibility(
    timeframe: str = Query(default="15m"),
    user: User = Depends(get_current_user),
):
    all_insts = market_data_manager.get_instruments()
    return [check_pair_compatibility(i.symbol, timeframe) for i in all_insts]


@router.get("/bots")
async def list_bots(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s_res = await db.execute(select(Strategy).where(Strategy.user_id == user.id))
    strat_names = {s.id: s.name for s in s_res.scalars().all()}
    res = await db.execute(select(TradingBot).where(TradingBot.user_id == user.id).order_by(TradingBot.created_at.desc()))
    return [_serialize_bot(b, strat_names.get(b.strategy_id, "")) for b in res.scalars().all()]


async def _get_approved_strategy_version(db: AsyncSession, strat: Strategy) -> Optional[int]:
    """Return latest APPROVED immutable StrategyVersion number for a strategy, or None."""
    sv_res = await db.execute(
        select(StrategyVersion)
        .where(StrategyVersion.strategy_id == strat.id, StrategyVersion.approval_status == "APPROVED")
        .order_by(StrategyVersion.version.desc())
    )
    sv = sv_res.scalars().first()
    if sv:
        return sv.version
    if strat.approval_status == "APPROVED":
        return strat.approved_version or strat.version
    return None


@router.post("/bots")
async def create_bot(
    payload: CreateBotReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    s_res = await db.execute(select(Strategy).where(Strategy.id == payload.strategy_id, Strategy.user_id == user.id))
    strat = s_res.scalar_one_or_none()
    if not strat:
        raise HTTPException(status_code=404, detail="Strategy not found")
    a_res = await db.execute(select(TradingAccount).where(TradingAccount.id == payload.account_id, TradingAccount.user_id == user.id))
    if not a_res.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Account not found")

    approved_ver = await _get_approved_strategy_version(db, strat)
    if payload.enable_immediately and approved_ver is None:
        raise HTTPException(
            status_code=400,
            detail="Only APPROVED strategies can start immediately. Approve this strategy in Strategy Lab first.",
        )

    cfg = json.loads(strat.config_json)
    chosen_tf = payload.timeframe or str(cfg.get("timeframe", "15m"))
    if chosen_tf not in VALID_BOT_TIMEFRAMES:
        raise HTTPException(status_code=400, detail=f"Unsupported timeframe '{chosen_tf}'. Use one of {sorted(VALID_BOT_TIMEFRAMES)}.")
    bot = TradingBot(
        user_id=user.id,
        account_id=payload.account_id,
        strategy_id=strat.id,
        strategy_version=approved_ver or strat.version,
        name=payload.name,
        status="ACTIVE" if payload.enable_immediately else "PAUSED",
        pairs_mode=payload.pairs_mode,
        symbols_json=json.dumps(payload.symbols or ["BTC-USD"]),
        per_pair_overrides_json=json.dumps(payload.per_pair_overrides or {}),
        timeframe=chosen_tf,
        risk_config_json=json.dumps({**DEFAULT_RISK_CONFIG, **(payload.risk_config or {})}),
        stats_json=json.dumps({"signals_count": 0, "trades_count": 0, "wins": 0, "net_pnl": 0.0, "daily_trades_today": 0}),
    )
    db.add(bot)
    await db.commit()
    await db.refresh(bot)
    return _serialize_bot(bot, strat.name)


@router.patch("/bots/{bot_id}")
async def update_bot(
    bot_id: str,
    payload: UpdateBotReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    reset_bars = False
    if payload.name is not None:
        bot.name = payload.name
    if payload.strategy_id is not None and payload.strategy_id != bot.strategy_id:
        s_res = await db.execute(select(Strategy).where(Strategy.id == payload.strategy_id, Strategy.user_id == user.id))
        new_strat = s_res.scalar_one_or_none()
        if not new_strat:
            raise HTTPException(status_code=404, detail="Strategy not found")
        bot.strategy_id = new_strat.id
        bot.strategy_version = new_strat.version
        reset_bars = True
    if payload.pairs_mode is not None:
        bot.pairs_mode = payload.pairs_mode
    if payload.symbols is not None:
        if not payload.symbols and (payload.pairs_mode or bot.pairs_mode) == "SPECIFIC":
            raise HTTPException(status_code=400, detail="Select at least one symbol for SPECIFIC pairs mode.")
        bot.symbols_json = json.dumps(payload.symbols)
        reset_bars = True
    if payload.timeframe is not None:
        if payload.timeframe not in VALID_BOT_TIMEFRAMES:
            raise HTTPException(status_code=400, detail=f"Unsupported timeframe '{payload.timeframe}'. Use one of {sorted(VALID_BOT_TIMEFRAMES)}.")
        if payload.timeframe != bot.timeframe:
            bot.timeframe = payload.timeframe
            reset_bars = True
    if payload.risk_config is not None:
        cur = json.loads(bot.risk_config_json)
        bot.risk_config_json = json.dumps({**cur, **payload.risk_config})
    if payload.per_pair_overrides is not None:
        bot.per_pair_overrides_json = json.dumps(payload.per_pair_overrides)
    if reset_bars:
        bot.last_evaluated_bar_json = "{}"
    await db.commit()
    await db.refresh(bot)
    strat_row = (await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))).scalar_one_or_none()
    return _serialize_bot(bot, strat_row.name if strat_row else "")


@router.get("/bots/{bot_id}/activity")
async def get_bot_activity(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    strat_row = (await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))).scalar_one_or_none()
    sig_res = await db.execute(
        select(BotSignal)
        .where(BotSignal.bot_id == bot.id, BotSignal.user_id == user.id)
        .order_by(BotSignal.created_at.desc())
        .limit(40)
    )
    notif_res = await db.execute(
        select(BotNotification)
        .where(BotNotification.bot_id == bot.id, BotNotification.user_id == user.id)
        .order_by(BotNotification.created_at.desc())
        .limit(30)
    )
    trades_out: List[Dict[str, Any]] = []
    if strat_row:
        t_res = await db.execute(
            select(Trade)
            .where(Trade.account_id == bot.account_id, Trade.strategy_tag == strat_row.name)
            .order_by(Trade.closed_at.desc())
            .limit(40)
        )
        trades_out = [
            {
                "id": t.id,
                "symbol": t.symbol,
                "side": t.side,
                "quantity": t.quantity,
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "net_pnl": t.net_pnl,
                "fees": t.fees,
                "close_reason": t.close_reason,
                "closed_at": t.closed_at.isoformat() if t.closed_at else None,
            }
            for t in t_res.scalars().all()
        ]
    pos_res = await db.execute(select(Position).where(Position.account_id == bot.account_id))
    bot_syms = set(json.loads(bot.symbols_json or "[]"))
    open_positions = [
        {
            "id": p.id,
            "symbol": p.symbol,
            "side": p.side,
            "quantity": p.quantity,
            "entry_price": p.avg_entry_price,
            "stop_loss": p.stop_loss,
            "take_profit": p.take_profit,
        }
        for p in pos_res.scalars().all()
        if bot.pairs_mode == "ALL_COMPATIBLE" or p.symbol in bot_syms
    ]
    return {
        "bot_id": bot.id,
        "strategy_approval_status": strat_row.approval_status if strat_row else "UNKNOWN",
        "approved_version": strat_row.approved_version if strat_row else None,
        "signals": [
            {
                "id": s.id,
                "symbol": s.symbol,
                "timeframe": s.timeframe,
                "side": s.side,
                "action": s.action,
                "price": s.price,
                "stop_loss": s.stop_loss,
                "take_profit": s.take_profit,
                "risk_reward": s.risk_reward,
                "reason_text": s.reason_text,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in sig_res.scalars().all()
        ],
        "notifications": [
            {
                "id": n.id,
                "event_type": n.event_type,
                "title": n.title,
                "message": n.message,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notif_res.scalars().all()
        ],
        "trades": trades_out,
        "open_positions": open_positions,
    }


@router.post("/bots/{bot_id}/action")
async def bot_action(
    bot_id: str,
    payload: BotActionReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    act = payload.action.lower()
    strat_row = (await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))).scalar_one_or_none()
    if act in ("enable", "resume", "start"):
        if not strat_row:
            raise HTTPException(status_code=404, detail="Linked strategy not found.")
        approved_ver = await _get_approved_strategy_version(db, strat_row)
        if approved_ver is None:
            raise HTTPException(
                status_code=400,
                detail="Only APPROVED, immutable strategy versions can execute. Approve this strategy in Strategy Lab first.",
            )
        bot.strategy_version = approved_ver
        bot.status = "ACTIVE"
        bot.halt_reason = None
    elif act == "pause":
        bot.status = "PAUSED"
        await emit_notification(db, user.id, "BOT_PAUSED", f"{bot.name} Paused", "Bot paused by user.", bot_id=bot.id)
    elif act == "stop":
        bot.status = "STOPPED"
        await emit_notification(db, user.id, "BOT_STOPPED", f"{bot.name} Stopped", "Bot stopped by user.", bot_id=bot.id)
    elif act == "duplicate":
        clone = TradingBot(
            user_id=user.id,
            account_id=bot.account_id,
            strategy_id=bot.strategy_id,
            strategy_version=bot.strategy_version,
            name=f"{bot.name} (Copy)",
            status="PAUSED",
            pairs_mode=bot.pairs_mode,
            symbols_json=bot.symbols_json,
            per_pair_overrides_json=bot.per_pair_overrides_json,
            timeframe=bot.timeframe,
            risk_config_json=bot.risk_config_json,
            stats_json=json.dumps({"signals_count": 0, "trades_count": 0, "wins": 0, "net_pnl": 0.0, "daily_trades_today": 0}),
        )
        db.add(clone)
        await db.commit()
        await db.refresh(clone)
        strat_row = (await db.execute(select(Strategy).where(Strategy.id == clone.strategy_id))).scalar_one_or_none()
        return _serialize_bot(clone, strat_row.name if strat_row else "")

    await db.commit()
    await db.refresh(bot)
    strat_row = (await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))).scalar_one_or_none()
    return _serialize_bot(bot, strat_row.name if strat_row else "")


@router.get("/bots/{bot_id}/activity")
async def get_bot_activity(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    strat_row = (await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))).scalar_one_or_none()
    sig_res = await db.execute(
        select(BotSignal)
        .where(BotSignal.bot_id == bot.id, BotSignal.user_id == user.id)
        .order_by(BotSignal.created_at.desc())
        .limit(40)
    )
    notif_res = await db.execute(
        select(BotNotification)
        .where(BotNotification.bot_id == bot.id, BotNotification.user_id == user.id)
        .order_by(BotNotification.created_at.desc())
        .limit(30)
    )
    trades_out: List[Dict[str, Any]] = []
    if strat_row:
        t_res = await db.execute(
            select(Trade)
            .where(Trade.account_id == bot.account_id, Trade.strategy_tag == strat_row.name)
            .order_by(Trade.closed_at.desc())
            .limit(40)
        )
        trades_out = [
            {
                "id": t.id,
                "symbol": t.symbol,
                "side": t.side,
                "quantity": t.quantity,
                "entry_price": t.entry_price,
                "exit_price": t.exit_price,
                "net_pnl": t.net_pnl,
                "fees": t.fees,
                "close_reason": t.close_reason,
                "closed_at": t.closed_at.isoformat() if t.closed_at else None,
            }
            for t in t_res.scalars().all()
        ]
    pos_res = await db.execute(select(Position).where(Position.account_id == bot.account_id))
    bot_syms = set(json.loads(bot.symbols_json or "[]"))
    open_positions = [
        {
            "id": p.id,
            "symbol": p.symbol,
            "side": p.side,
            "quantity": p.quantity,
            "entry_price": p.avg_entry_price,
            "stop_loss": p.stop_loss,
            "take_profit": p.take_profit,
        }
        for p in pos_res.scalars().all()
        if bot.pairs_mode == "ALL_COMPATIBLE" or p.symbol in bot_syms
    ]
    return {
        "bot_id": bot.id,
        "strategy_approval_status": strat_row.approval_status if strat_row else "UNKNOWN",
        "approved_version": strat_row.approved_version if strat_row else None,
        "signals": [
            {
                "id": s.id,
                "symbol": s.symbol,
                "timeframe": s.timeframe,
                "side": s.side,
                "action": s.action,
                "price": s.price,
                "stop_loss": s.stop_loss,
                "take_profit": s.take_profit,
                "risk_reward": s.risk_reward,
                "reason_text": s.reason_text,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in sig_res.scalars().all()
        ],
        "notifications": [
            {
                "id": n.id,
                "event_type": n.event_type,
                "title": n.title,
                "message": n.message,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notif_res.scalars().all()
        ],
        "trades": trades_out,
        "open_positions": open_positions,
    }


@router.post("/bots/{bot_id}/scan")
async def scan_bot_now(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    sigs = await bot_runner.evaluate_bot(db, bot, force=True)
    await db.commit()
    await db.refresh(bot)
    s_res = await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))
    strat = s_res.scalar_one_or_none()
    serialized = _serialize_bot(bot, strat.name if strat else "")
    return {
        "bot": serialized,
        "signals_created": len(sigs),
        "scan_summary": serialized["stats"].get("last_scan_summary", "Scanned"),
    }


@router.delete("/bots/{bot_id}")
async def delete_bot(
    bot_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")
    await db.delete(bot)
    await db.commit()
    return {"status": "deleted", "id": bot_id}


@router.post("/bots/emergency-stop-all")
async def emergency_stop_all(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(TradingBot).where(TradingBot.user_id == user.id, TradingBot.status == "ACTIVE")
    )
    active_bots = list(res.scalars().all())
    for b in active_bots:
        b.status = "STOPPED"
        b.halt_reason = "Emergency Stop All Bots triggered"
    await emit_notification(
        db,
        user.id,
        "BOT_STOPPED",
        "Emergency Stop Triggered",
        f"Stopped {len(active_bots)} active bot(s).",
    )
    await db.commit()
    return {"stopped_count": len(active_bots)}


@router.post("/bots/{bot_id}/assistant")
async def bot_assistant(
    bot_id: str,
    payload: AssistantReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    b_res = await db.execute(select(TradingBot).where(TradingBot.id == bot_id, TradingBot.user_id == user.id))
    bot = b_res.scalar_one_or_none()
    if not bot:
        raise HTTPException(status_code=404, detail="Bot not found")

    s_res = await db.execute(select(Strategy).where(Strategy.id == bot.strategy_id))
    strat = s_res.scalar_one()

    sig_res = await db.execute(
        select(BotSignal).where(BotSignal.bot_id == bot.id).order_by(BotSignal.created_at.desc()).limit(50)
    )
    signals = list(sig_res.scalars().all())

    trd_res = await db.execute(
        select(Trade)
        .where(Trade.account_id == bot.account_id, Trade.strategy_tag == strat.name)
        .order_by(Trade.closed_at.desc())
        .limit(50)
    )
    trades = list(trd_res.scalars().all())

    bt_res = await db.execute(
        select(BacktestRun)
        .where(BacktestRun.strategy_id == strat.id)
        .order_by(BacktestRun.created_at.desc())
        .limit(1)
    )
    latest_bt = bt_res.scalar_one_or_none()

    return answer_bot_question(payload.question, bot, strat, signals, trades, latest_bt)


@router.get("/signals")
async def list_signals(
    symbol: Optional[str] = None,
    bot_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(BotSignal).where(BotSignal.user_id == user.id).order_by(BotSignal.created_at.desc()).limit(100)
    if symbol:
        q = q.where(BotSignal.symbol == symbol.upper())
    if bot_id:
        q = q.where(BotSignal.bot_id == bot_id)
    res = await db.execute(q)
    return [
        {
            "id": s.id,
            "bot_id": s.bot_id,
            "bot_name": s.bot_name,
            "strategy_name": s.strategy_name,
            "symbol": s.symbol,
            "timeframe": s.timeframe,
            "side": s.side,
            "action": s.action,
            "price": s.price,
            "stop_loss": s.stop_loss,
            "take_profit": s.take_profit,
            "risk_reward": s.risk_reward,
            "reason_text": s.reason_text,
            "satisfied_conditions": json.loads(s.satisfied_conditions_json or "[]"),
            "indicator_values": json.loads(s.indicator_values_json or "{}"),
            "order_id": s.order_id,
            "bar_time": s.bar_time,
            "created_at": s.created_at,
        }
        for s in res.scalars().all()
    ]


@router.get("/notifications")
async def list_notifications(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(BotNotification)
        .where(BotNotification.user_id == user.id)
        .order_by(BotNotification.created_at.desc())
        .limit(50)
    )
    return [
        {
            "id": n.id,
            "bot_id": n.bot_id,
            "event_type": n.event_type,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at,
        }
        for n in res.scalars().all()
    ]


@router.post("/notifications/read-all")
async def mark_notifications_read(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await db.execute(
        update(BotNotification).where(BotNotification.user_id == user.id).values(is_read=True)
    )
    await db.commit()
    return {"status": "ok"}


@router.get("/dashboard")
async def apexpilot_dashboard(
    account_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    b_res = await db.execute(select(TradingBot).where(TradingBot.user_id == user.id))
    bots = list(b_res.scalars().all())
    active_bots = sum(1 for b in bots if b.status == "ACTIVE")

    sig_res = await db.execute(select(BotSignal).where(BotSignal.user_id == user.id))
    signals = list(sig_res.scalars().all())

    # Bot-attributed trades (strategy_tag matching any user strategy)
    s_res = await db.execute(select(Strategy).where(Strategy.user_id == user.id))
    strat_names = {s.name for s in s_res.scalars().all()}

    acc_q = select(TradingAccount).where(TradingAccount.user_id == user.id)
    if account_id:
        acc_q = acc_q.where(TradingAccount.id == account_id)
    acc_ids = [a.id for a in (await db.execute(acc_q)).scalars().all()]

    bot_trades: List[Trade] = []
    open_positions = 0
    if acc_ids:
        t_res = await db.execute(select(Trade).where(Trade.account_id.in_(acc_ids)))
        bot_trades = [t for t in t_res.scalars().all() if t.strategy_tag and t.strategy_tag in strat_names]
        p_res = await db.execute(select(Position).where(Position.account_id.in_(acc_ids)))
        open_positions = len(list(p_res.scalars().all()))

    today = datetime.now(timezone.utc).date()
    today_pnl = sum(t.net_pnl for t in bot_trades if t.closed_at.date() == today)
    total_pnl = sum(t.net_pnl for t in bot_trades)
    wins = sum(1 for t in bot_trades if t.net_pnl > 0)
    win_rate = round((wins / len(bot_trades) * 100.0), 2) if bot_trades else 0.0

    return {
        "active_bots": active_bots,
        "total_bots": len(bots),
        "today_bot_pnl": round(today_pnl, 2),
        "total_bot_pnl": round(total_pnl, 2),
        "total_signals": len(signals),
        "win_rate": win_rate,
        "open_positions": open_positions,
    }


class CodeLabTestReq(BaseModel):
    code: str = Field(min_length=1, max_length=16000)
    symbol: str = "BTC-USD"
    timeframe: str = Field(default="15m", pattern="^(1m|5m|15m|1h|4h|1d)$")
    bars: int = Field(default=120, ge=35, le=300)
    indicators: Optional[Dict[str, Any]] = None


@router.get("/code-lab/templates")
async def get_code_lab_templates(user: User = Depends(get_current_user)):
    from app.apexpilot.code_sandbox import CODE_LAB_TEMPLATES
    return {"templates": CODE_LAB_TEMPLATES}


@router.post("/code-lab/test")
async def test_code_lab_strategy(
    payload: CodeLabTestReq,
    user: User = Depends(get_current_user),
):
    from app.apexpilot.code_sandbox import (
        evaluate_python_series_in_sandbox,
        validate_python_strategy_ast,
    )

    ast_res = validate_python_strategy_ast(payload.code)
    if not ast_res["valid"]:
        return {
            "valid": False,
            "ok": False,
            "errors": ast_res["errors"],
            "error": ast_res["errors"][0]["message"],
            "line": ast_res["errors"][0].get("line", 1),
            "logs": [],
            "signals": [],
            "bars_evaluated": 0,
            "runtime_ms": 0.0,
        }

    candles = await market_data_manager.get_candles(payload.symbol.upper(), payload.timeframe, payload.bars)
    if len(candles) < 35:
        return {
            "valid": True,
            "ok": False,
            "errors": [],
            "error": f"Insufficient historical candles for {payload.symbol} ({len(candles)} < 35).",
            "line": 1,
            "logs": [],
            "signals": [],
            "bars_evaluated": len(candles),
            "runtime_ms": 0.0,
        }

    indices = list(range(30, len(candles)))
    res = evaluate_python_series_in_sandbox(
        payload.code,
        candles,
        payload.indicators or {},
        indices,
        timeout_sec=6.0,
    )
    all_results = res.get("results") or []
    triggered = [r for r in all_results if r.get("signal") in ("BUY", "SELL")]
    last_idx = str(len(candles) - 1)
    return {
        "valid": True,
        "ok": bool(res.get("ok")),
        "error": res.get("error"),
        "line": res.get("line", 1),
        "errors": res.get("errors", []),
        "logs": res.get("logs", []),
        "signals": triggered[-20:],
        "signals_count": len(triggered),
        "bars_evaluated": len(all_results),
        "runtime_ms": res.get("runtime_ms", 0.0),
        "last_snapshot": (res.get("snapshots") or {}).get(last_idx, {}),
    }


@router.get("/risk/dashboard")
async def get_risk_dashboard(
    account_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.engine.risk import compute_portfolio_risk_report
    from app.models.apexpilot import RiskEvent

    acc_q = select(TradingAccount).where(TradingAccount.user_id == user.id)
    if account_id:
        acc_q = acc_q.where(TradingAccount.id == account_id)
    account = (await db.execute(acc_q)).scalars().first()
    if not account:
        raise HTTPException(status_code=404, detail="Trading account not found")

    positions = list((await db.execute(select(Position).where(Position.account_id == account.id))).scalars().all())
    bots = list((await db.execute(select(TradingBot).where(TradingBot.user_id == user.id))).scalars().all())
    events = list(
        (
            await db.execute(
                select(RiskEvent)
                .where(RiskEvent.user_id == user.id)
                .order_by(RiskEvent.created_at.desc())
                .limit(30)
            )
        )
        .scalars()
        .all()
    )
    return compute_portfolio_risk_report(account, positions, bots, market_data_manager.latest_ticks, events)


@router.post("/risk/kill-switch")
async def portfolio_kill_switch(
    account_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.engine.risk import record_risk_event

    acc_q = select(TradingAccount).where(TradingAccount.user_id == user.id)
    if account_id:
        acc_q = acc_q.where(TradingAccount.id == account_id)
    accounts = list((await db.execute(acc_q)).scalars().all())
    for a in accounts:
        a.is_trading_halted = True
        a.halt_reason = "Portfolio Emergency Kill Switch activated"

    bots = list((await db.execute(select(TradingBot).where(TradingBot.user_id == user.id, TradingBot.status == "ACTIVE"))).scalars().all())
    for b in bots:
        b.status = "STOPPED"
        b.halt_reason = "Portfolio Emergency Kill Switch activated"

    await record_risk_event(
        db,
        user_id=user.id,
        event_type="PORTFOLIO_KILL_SWITCH",
        message=f"Emergency Kill Switch halted {len(accounts)} account(s) and stopped {len(bots)} active bot(s).",
        severity="CRITICAL",
        account_id=accounts[0].id if accounts else None,
    )
    await db.commit()
    return {"status": "halted", "accounts_halted": len(accounts), "bots_stopped": len(bots)}


@router.post("/risk/resume-account")
async def resume_risk_account(
    account_id: str = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.engine.risk import evaluate_account_risk, record_risk_event

    account = (
        await db.execute(select(TradingAccount).where(TradingAccount.id == account_id, TradingAccount.user_id == user.id))
    ).scalar_one_or_none()
    if not account:
        raise HTTPException(status_code=404, detail="Trading account not found")

    positions = list((await db.execute(select(Position).where(Position.account_id == account.id))).scalars().all())
    # Temporarily clear halt flag to check if real drawdown/daily loss limits are still breached
    prev_halt = account.is_trading_halted
    account.is_trading_halted = False
    breached, reason = evaluate_account_risk(account, positions, market_data_manager.latest_ticks)
    if breached:
        account.is_trading_halted = prev_halt
        raise HTTPException(status_code=400, detail=f"Cannot resume while risk limit is breached: {reason}")

    account.halt_reason = None
    await record_risk_event(
        db,
        user_id=user.id,
        event_type="ACCOUNT_RESUMED",
        message=f"Account '{account.name}' trading resumed by user.",
        severity="INFO",
        account_id=account.id,
    )
    await db.commit()
    return {"status": "active", "account_id": account.id}


class CopilotChatReq(BaseModel):
    question: str = Field(min_length=2, max_length=1200)
    bot_id: Optional[str] = None
    account_id: Optional[str] = None


class RecommendationRespondReq(BaseModel):
    action: Literal["ACCEPT", "REJECT"]


@router.get("/copilot/history")
async def get_copilot_history(
    limit: int = Query(default=40, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.apexpilot import CopilotMessage

    rows = list(
        (
            await db.execute(
                select(CopilotMessage)
                .where(CopilotMessage.user_id == user.id)
                .order_by(CopilotMessage.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return {
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "text": m.text,
                "bot_id": m.bot_id,
                "facts": json.loads(m.facts_json) if m.facts_json else {},
                "data_sources": json.loads(m.data_sources_json) if m.data_sources_json else [],
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in reversed(rows)
        ]
    }


@router.post("/copilot/chat")
async def copilot_chat(
    payload: CopilotChatReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.apexpilot.assistant import build_copilot_response
    from app.engine.risk import compute_portfolio_risk_report
    from app.models.apexpilot import CopilotMessage, RiskEvent
    from app.services.analytics import compute_advanced_analytics

    acc_q = select(TradingAccount).where(TradingAccount.user_id == user.id)
    if payload.account_id:
        acc_q = acc_q.where(TradingAccount.id == payload.account_id)
    account = (await db.execute(acc_q)).scalars().first()

    bots = list((await db.execute(select(TradingBot).where(TradingBot.user_id == user.id))).scalars().all())
    strategies = list((await db.execute(select(Strategy).where(Strategy.user_id == user.id))).scalars().all())
    backtests = list(
        (
            await db.execute(
                select(BacktestRun).where(BacktestRun.user_id == user.id).order_by(BacktestRun.created_at.desc()).limit(10)
            )
        )
        .scalars()
        .all()
    )
    signals = list(
        (
            await db.execute(
                select(BotSignal).where(BotSignal.user_id == user.id).order_by(BotSignal.created_at.desc()).limit(50)
            )
        )
        .scalars()
        .all()
    )

    trades: List[Trade] = []
    risk_report: Optional[Dict[str, Any]] = None
    analytics_data: Optional[Dict[str, Any]] = None
    if account:
        trades = list(
            (await db.execute(select(Trade).where(Trade.account_id == account.id).order_by(Trade.closed_at.desc())))
            .scalars()
            .all()
        )
        positions = list((await db.execute(select(Position).where(Position.account_id == account.id))).scalars().all())
        events = list(
            (
                await db.execute(
                    select(RiskEvent).where(RiskEvent.user_id == user.id).order_by(RiskEvent.created_at.desc()).limit(20)
                )
            )
            .scalars()
            .all()
        )
        risk_report = compute_portfolio_risk_report(account, positions, bots, market_data_manager.latest_ticks, events)
        analytics_data = compute_advanced_analytics(account, trades, bots=bots, backtests=backtests)

    selected_bot = next((b for b in bots if b.id == payload.bot_id), None) if payload.bot_id else None
    reply = build_copilot_response(
        question=payload.question,
        account_risk=risk_report,
        analytics_data=analytics_data,
        bots=bots,
        strategies=strategies,
        backtests=backtests,
        signals=signals,
        trades=trades,
        selected_bot=selected_bot,
    )

    db.add(CopilotMessage(user_id=user.id, bot_id=payload.bot_id, role="user", text=payload.question))
    db.add(
        CopilotMessage(
            user_id=user.id,
            bot_id=payload.bot_id,
            role="assistant",
            text=reply["answer"] + (f"\n\n{reply['suggestion']}" if reply.get("suggestion") else ""),
            facts_json=json.dumps(reply.get("facts") or {}),
            data_sources_json=json.dumps(reply.get("data_sources") or []),
        )
    )
    await db.commit()
    return reply


@router.get("/copilot/recommendations")
async def list_copilot_recommendations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.apexpilot import AIRecommendation

    rows = list(
        (
            await db.execute(
                select(AIRecommendation)
                .where(AIRecommendation.user_id == user.id)
                .order_by(AIRecommendation.created_at.desc())
                .limit(20)
            )
        )
        .scalars()
        .all()
    )
    return {
        "recommendations": [
            {
                "id": r.id,
                "strategy_id": r.strategy_id,
                "title": r.title,
                "rationale": r.rationale,
                "evidence": json.loads(r.evidence_json) if r.evidence_json else {},
                "suggested_patch": json.loads(r.suggested_patch_json) if r.suggested_patch_json else {},
                "status": r.status,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/copilot/recommendations/generate")
async def generate_copilot_recommendations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.apexpilot.assistant import generate_evidence_recommendations
    from app.engine.risk import compute_portfolio_risk_report
    from app.models.apexpilot import AIRecommendation, RiskEvent

    strategies = list((await db.execute(select(Strategy).where(Strategy.user_id == user.id))).scalars().all())
    backtests = list(
        (
            await db.execute(
                select(BacktestRun).where(BacktestRun.user_id == user.id).order_by(BacktestRun.created_at.desc()).limit(5)
            )
        )
        .scalars()
        .all()
    )
    account = (await db.execute(select(TradingAccount).where(TradingAccount.user_id == user.id))).scalars().first()
    trades: List[Trade] = []
    risk_report = None
    if account:
        trades = list((await db.execute(select(Trade).where(Trade.account_id == account.id))).scalars().all())
        positions = list((await db.execute(select(Position).where(Position.account_id == account.id))).scalars().all())
        bots = list((await db.execute(select(TradingBot).where(TradingBot.user_id == user.id))).scalars().all())
        events = list((await db.execute(select(RiskEvent).where(RiskEvent.user_id == user.id).limit(10))).scalars().all())
        risk_report = compute_portfolio_risk_report(account, positions, bots, market_data_manager.latest_ticks, events)

    items = generate_evidence_recommendations(strategies, trades, backtests, risk_report)
    created = []
    for it in items:
        rec = AIRecommendation(
            user_id=user.id,
            strategy_id=it.get("strategy_id"),
            title=it["title"],
            rationale=it["rationale"],
            evidence_json=json.dumps(it.get("evidence") or {}),
            suggested_patch_json=json.dumps(it.get("suggested_patch") or {}),
            status="PENDING",
        )
        db.add(rec)
        created.append(rec)
    await db.commit()
    return {
        "generated_count": len(created),
        "recommendations": [
            {
                "id": r.id,
                "strategy_id": r.strategy_id,
                "title": r.title,
                "rationale": r.rationale,
                "evidence": json.loads(r.evidence_json) if r.evidence_json else {},
                "suggested_patch": json.loads(r.suggested_patch_json) if r.suggested_patch_json else {},
                "status": r.status,
            }
            for r in created
        ],
    }


@router.post("/copilot/recommendations/{rec_id}/respond")
async def respond_copilot_recommendation(
    rec_id: str,
    payload: RecommendationRespondReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.apexpilot import AIRecommendation

    rec = (
        await db.execute(select(AIRecommendation).where(AIRecommendation.id == rec_id, AIRecommendation.user_id == user.id))
    ).scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    if payload.action == "REJECT":
        rec.status = "REJECTED"
        await db.commit()
        return {"id": rec.id, "status": "REJECTED"}

    rec.status = "ACCEPTED"
    new_version = None
    if rec.strategy_id and rec.suggested_patch_json:
        strat = (
            await db.execute(select(Strategy).where(Strategy.id == rec.strategy_id, Strategy.user_id == user.id))
        ).scalar_one_or_none()
        if strat:
            patch = json.loads(rec.suggested_patch_json)
            cfg = json.loads(strat.config_json)
            cfg.update(patch)
            strat.version += 1
            strat.config_json = json.dumps(cfg)
            strat.approval_status = "DRAFT"  # Must still be validated, backtested & explicitly approved by user
            db.add(
                StrategyVersion(
                    strategy_id=strat.id,
                    version=strat.version,
                    dna_hash=compute_strategy_dna(cfg),
                    config_json=strat.config_json,
                    dsl_json=strat.dsl_json,
                    visual_graph_json=strat.visual_graph_json,
                    approval_status="DRAFT",
                    change_note=f"AI Copilot recommendation accepted as DRAFT: {rec.title}",
                )
            )
            new_version = strat.version

    await db.commit()
    return {"id": rec.id, "status": "ACCEPTED", "draft_version_created": new_version}
