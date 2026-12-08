import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.apexpilot.ai_parser import parse_strategy_prompt
from app.apexpilot.assistant import answer_bot_question
from app.apexpilot.backtester import run_backtest
from app.apexpilot.bot_runner import (
    DEFAULT_RISK_CONFIG,
    bot_runner,
    check_pair_compatibility,
    emit_notification,
)
from app.apexpilot.prebuilt import PREBUILT_STRATEGIES
from app.apexpilot.rule_engine import compute_strategy_dna
from app.core.database import get_db
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.apexpilot import (
    BacktestRun,
    BotNotification,
    BotSignal,
    Strategy,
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


class CreateStrategyReq(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    source_prompt: Optional[str] = None
    config: Dict[str, Any]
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
    config: Dict[str, Any]
    change_note: str = "Updated parameters"


class BacktestReq(BaseModel):
    strategy_id: str
    symbols: List[str] = Field(default_factory=lambda: ["BTC-USD"])
    timeframe: Optional[str] = None
    initial_capital: float = Field(default=100000.0, gt=100)
    risk_per_trade_pct: float = Field(default=1.0, gt=0, le=25)
    leverage: float = Field(default=1.0, ge=1.0, le=50.0)
    spread_bps: float = Field(default=2.0, ge=0, le=100)
    commission_bps: float = Field(default=5.0, ge=0, le=100)
    slippage_bps: float = Field(default=1.5, ge=0, le=100)
    lookback_days: int = Field(default=365, ge=7, le=365)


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


class UpdateBotReq(BaseModel):
    name: Optional[str] = None
    pairs_mode: Optional[Literal["SPECIFIC", "ALL_COMPATIBLE"]] = None
    symbols: Optional[List[str]] = None
    timeframe: Optional[str] = None
    risk_config: Optional[Dict[str, Any]] = None
    per_pair_overrides: Optional[Dict[str, Any]] = None


class BotActionReq(BaseModel):
    action: Literal["enable", "pause", "resume", "stop", "duplicate"]


class AssistantReq(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


def _serialize_strategy(s: Strategy) -> Dict[str, Any]:
    return {
        "id": s.id,
        "user_id": s.user_id,
        "name": s.name,
        "description": s.description,
        "source_prompt": s.source_prompt,
        "dna_hash": s.dna_hash,
        "version": s.version,
        "config": json.loads(s.config_json),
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


@router.get("/strategies")
async def list_strategies(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Strategy).where(Strategy.user_id == user.id).order_by(Strategy.updated_at.desc())
    )
    return [_serialize_strategy(s) for s in res.scalars().all()]


@router.post("/strategies")
async def create_strategy(
    payload: CreateStrategyReq,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    dna = compute_strategy_dna(payload.config)
    strat = Strategy(
        user_id=user.id,
        name=payload.name,
        description=payload.description,
        source_prompt=payload.source_prompt,
        dna_hash=dna,
        version=1,
        config_json=json.dumps(payload.config),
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
            config_json=strat.config_json,
            change_note="Initial validated strategy",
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
                timeframe=str(payload.config.get("timeframe", "15m")),
                risk_config_json=json.dumps({
                    **DEFAULT_RISK_CONFIG,
                    "risk_per_trade_pct": float(payload.config.get("risk_per_trade_pct", 1.0)),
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
    strat.version += 1
    strat.dna_hash = compute_strategy_dna(payload.config)
    strat.config_json = json.dumps(payload.config)

    db.add(
        StrategyVersion(
            strategy_id=strat.id,
            version=strat.version,
            dna_hash=strat.dna_hash,
            config_json=strat.config_json,
            change_note=payload.change_note,
        )
    )
    await db.commit()
    await db.refresh(strat)
    return _serialize_strategy(strat)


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

    cfg = json.loads(strat.config_json)
    tf = payload.timeframe or str(cfg.get("timeframe", "15m"))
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
        strategy_version=strat.version,
        timeframe=tf,
        symbols_json=json.dumps(payload.symbols),
        params_json=json.dumps(payload.model_dump()),
        metrics_json=json.dumps(result["metrics"]),
        robustness_json=json.dumps(result["robustness"]),
        equity_curve_json=json.dumps(result["equity_curve"]),
        trades_json=json.dumps(result["trades"]),
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)
    return {
        "id": run.id,
        "strategy_id": strat.id,
        "strategy_version": strat.version,
        "timeframe": tf,
        "symbols": payload.symbols,
        **result,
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
    return [
        {
            "id": r.id,
            "strategy_id": r.strategy_id,
            "strategy_version": r.strategy_version,
            "timeframe": r.timeframe,
            "symbols": json.loads(r.symbols_json),
            "metrics": json.loads(r.metrics_json),
            "robustness": json.loads(r.robustness_json),
            "equity_curve": json.loads(r.equity_curve_json),
            "trades": json.loads(r.trades_json),
            "created_at": r.created_at,
        }
        for r in res.scalars().all()
    ]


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

    cfg = json.loads(strat.config_json)
    bot = TradingBot(
        user_id=user.id,
        account_id=payload.account_id,
        strategy_id=strat.id,
        strategy_version=strat.version,
        name=payload.name,
        status="ACTIVE" if payload.enable_immediately else "PAUSED",
        pairs_mode=payload.pairs_mode,
        symbols_json=json.dumps(payload.symbols),
        per_pair_overrides_json=json.dumps(payload.per_pair_overrides or {}),
        timeframe=payload.timeframe or str(cfg.get("timeframe", "15m")),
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
    if payload.name is not None:
        bot.name = payload.name
    if payload.pairs_mode is not None:
        bot.pairs_mode = payload.pairs_mode
    if payload.symbols is not None:
        bot.symbols_json = json.dumps(payload.symbols)
    if payload.timeframe is not None:
        bot.timeframe = payload.timeframe
    if payload.risk_config is not None:
        cur = json.loads(bot.risk_config_json)
        bot.risk_config_json = json.dumps({**cur, **payload.risk_config})
    if payload.per_pair_overrides is not None:
        bot.per_pair_overrides_json = json.dumps(payload.per_pair_overrides)
    await db.commit()
    await db.refresh(bot)
    return _serialize_bot(bot)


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

    act = payload.action
    if act in ("enable", "resume"):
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
        return _serialize_bot(clone)

    await db.commit()
    await db.refresh(bot)
    return _serialize_bot(bot)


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
