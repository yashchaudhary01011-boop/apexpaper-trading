"""ApexPilot AI Trading Assistant.

Answers questions strictly from actual strategy config, backtests, signals, and
closed trade records — never invents statistics.
"""
import json
from collections import defaultdict
from typing import Any, Dict, List, Optional

from app.models.apexpilot import BacktestRun, BotSignal, Strategy, TradingBot
from app.models.trade import Trade


def answer_bot_question(
    question: str,
    bot: TradingBot,
    strategy: Strategy,
    signals: List[BotSignal],
    trades: List[Trade],
    latest_backtest: Optional[BacktestRun] = None,
) -> Dict[str, Any]:
    q = (question or "").strip().lower()
    cfg = json.loads(strategy.config_json)

    # 1. Explain in Hindi
    if "hindi" in q or "hinglish" in q or "samjhao" in q:
        return {
            "answer": strategy.explanation_hi or strategy.explanation_en,
            "suggested_modification": None,
        }

    # 2. Why did bot enter this trade?
    if "enter" in q or "kyu liya" in q or "kyun liya" in q:
        executed = [s for s in signals if s.action == "EXECUTED"]
        if not executed:
            return {"answer": f"Bot '{bot.name}' has not executed any trades yet.", "suggested_modification": None}
        last = executed[0]
        inds = json.loads(last.indicator_values_json or "{}")
        return {
            "answer": (
                f"Latest executed trade: {last.side} {last.symbol} on {last.timeframe} @ {last.price}. "
                f"Reason: {last.reason_text}. SL={last.stop_loss}, TP={last.take_profit}, R:R={last.risk_reward}. "
                f"Key indicators at entry: close={inds.get('close')}, ema_fast={inds.get('ema_fast')}, "
                f"ema_slow={inds.get('ema_slow')}, rsi={inds.get('rsi')}."
            ),
            "suggested_modification": None,
        }

    # 3. Why did it skip a trade?
    if "skip" in q or "reject" in q:
        skipped = [s for s in signals if s.action in ("SKIPPED", "REJECTED")]
        if not skipped:
            return {"answer": f"No skipped or rejected signals recorded for bot '{bot.name}'.", "suggested_modification": None}
        last = skipped[0]
        return {
            "answer": f"Latest {last.action} signal on {last.symbol} ({last.side} @ {last.price}): {last.reason_text}",
            "suggested_modification": None,
        }

    # 4. Which pairs perform best?
    if "pair" in q or "symbol" in q or "best" in q:
        if not trades:
            return {"answer": "No closed bot trades recorded yet to rank pairs.", "suggested_modification": None}
        by_sym: Dict[str, List[float]] = defaultdict(list)
        for t in trades:
            by_sym[t.symbol].append(t.net_pnl)
        ranked = sorted(
            ((s, sum(v), len(v), sum(1 for x in v if x > 0)) for s, v in by_sym.items()),
            key=lambda x: x[1],
            reverse=True,
        )
        lines = [f"{s}: ${pnl:+.2f} ({w}/{n} wins)" for s, pnl, n, w in ranked]
        return {"answer": "Pair performance (actual closed trades): " + " | ".join(lines), "suggested_modification": None}

    # 5. Explain last 10 trades
    if "10" in q or "last" in q or "recent" in q:
        if not trades:
            return {"answer": "No closed trades recorded yet for this strategy/bot.", "suggested_modification": None}
        recent = trades[:10]
        total_pnl = sum(t.net_pnl for t in recent)
        wins = sum(1 for t in recent if t.net_pnl > 0)
        summary = "; ".join(
            f"{t.symbol} {t.side} ${t.net_pnl:+.2f} ({t.close_reason})" for t in recent
        )
        return {
            "answer": f"Last {len(recent)} trades: {wins}/{len(recent)} wins, Net P&L ${total_pnl:+.2f}. Details: {summary}",
            "suggested_modification": None,
        }

    # 6. Overfitted / Weaknesses
    if "overfit" in q or "weak" in q or "robust" in q:
        if not latest_backtest:
            return {
                "answer": "No backtest run found for this strategy yet. Run a backtest in Backtesting Lab to compute the Robustness Score and out-of-sample overfitting check.",
                "suggested_modification": None,
            }
        rob = json.loads(latest_backtest.robustness_json)
        return {
            "answer": (
                f"Robustness Score: {rob['score']}/100 (Grade {rob['grade']}). "
                f"Strengths: {', '.join(rob.get('strengths', [])) or 'None'}. "
                f"Weaknesses: {', '.join(rob.get('weaknesses', [])) or 'None'}. "
                f"Warnings: {' '.join(rob.get('warnings', []))}"
            ),
            "suggested_modification": None,
        }

    # 7. Why is my strategy losing?
    if "losing" in q or "loss" in q or "improve" in q:
        if not trades and not latest_backtest:
            return {
                "answer": "No closed trades or backtests yet to diagnose losses.",
                "suggested_modification": None,
            }
        sl_hits = sum(1 for t in trades if t.close_reason == "STOP_LOSS")
        total_t = len(trades)
        net_t = sum(t.net_pnl for t in trades)
        suggested_sl = round(float(cfg.get("sl_pct", 1.5)) * 1.25, 2)
        suggested_tp = round(float(cfg.get("tp_pct", 3.0)) * 1.15, 2)
        return {
            "answer": (
                f"Actual trade stats: {total_t} closed trades, Net P&L ${net_t:+.2f}, Stop-Loss hits: {sl_hits}. "
                + (
                    "Frequent SL hits suggest stops may be too tight for current volatility."
                    if total_t > 0 and sl_hits / total_t >= 0.5
                    else "Review entry filter alignment and out-of-sample backtest metrics."
                )
            ),
            "suggested_modification": {
                "note": "Widen SL/TP slightly to reduce noise stop-outs (creates new version upon your approval)",
                "config_patch": {"sl_pct": suggested_sl, "tp_pct": suggested_tp},
            },
        }

    return {
        "answer": (
            f"Bot '{bot.name}' runs strategy '{strategy.name}' (v{strategy.version}, DNA {strategy.dna_hash}) "
            f"on {bot.timeframe}. {strategy.explanation_en} "
            f"Ask me: 'Why did my bot enter this trade?', 'Why did it skip a trade?', 'Explain my strategy in Hindi', "
            f"'Which pairs perform best?', 'Explain my last 10 trades', 'Is my strategy overfitted?', or 'Why is my strategy losing?'."
        ),
        "suggested_modification": None,
    }


def build_copilot_response(
    question: str,
    account_risk: Optional[Dict[str, Any]],
    analytics_data: Optional[Dict[str, Any]],
    bots: List[TradingBot],
    strategies: List[Strategy],
    backtests: List[BacktestRun],
    signals: List[BotSignal],
    trades: List[Trade],
    selected_bot: Optional[TradingBot] = None,
) -> Dict[str, Any]:
    """Grounded, deterministic-first Copilot responder across all user-authorized data."""
    q = (question or "").strip().lower()
    sources: List[str] = []
    facts: Dict[str, Any] = {}
    suggestion: Optional[str] = None

    # If a specific bot is targeted and it's a bot-specific question, reuse answer_bot_question
    if selected_bot:
        strat = next((s for s in strategies if s.id == selected_bot.strategy_id), None)
        bt = next((b for b in backtests if b.strategy_id == selected_bot.strategy_id), None)
        if strat and any(k in q for k in ("enter", "skip", "reject", "pair", "10", "hindi", "hinglish", "halt")):
            bot_sigs = [s for s in signals if s.bot_id == selected_bot.id]
            bot_trades = [t for t in trades if t.strategy_tag == strat.name]
            base = answer_bot_question(question, selected_bot, strat, bot_sigs, bot_trades, bt)
            return {
                "answer": base["answer"],
                "facts": {
                    "bot": selected_bot.name,
                    "status": selected_bot.status,
                    "halt_reason": selected_bot.halt_reason,
                    "signals_inspected": len(bot_sigs),
                    "trades_inspected": len(bot_trades),
                },
                "data_sources": ["TradingBot", "BotSignal", "Trade", "Strategy"],
                "suggestion": base.get("suggested_modification"),
            }

    # 1. Portfolio Risk & Drawdown
    if any(k in q for k in ("risk", "exposure", "drawdown", "kill", "utilization", "margin", "correlation")):
        if not account_risk:
            return {
                "answer": "No trading account risk snapshot available yet.",
                "facts": {},
                "data_sources": [],
                "suggestion": None,
            }
        sources = ["TradingAccount", "Position", "TradingBot", "RiskEvent"]
        facts = {
            "equity": account_risk.get("equity"),
            "total_exposure_usd": account_risk.get("total_exposure_usd"),
            "capital_utilization_pct": account_risk.get("capital_utilization_pct"),
            "drawdown_pct": account_risk.get("drawdown_pct"),
            "daily_pnl_pct": account_risk.get("daily_pnl_pct"),
            "risk_score": account_risk.get("risk_score"),
            "risk_level": account_risk.get("risk_level"),
        }
        alerts = account_risk.get("alerts") or []
        alert_txt = "; ".join(a["message"] for a in alerts[:3]) if alerts else "No active risk alerts."
        answer = (
            f"[FACT] Portfolio Risk Score: {facts['risk_score']}/100 ({facts['risk_level']}). "
            f"Equity: ${facts['equity']}, Combined Exposure: ${facts['total_exposure_usd']} "
            f"(Utilization: {facts['capital_utilization_pct']}%), Drawdown: {facts['drawdown_pct']}%, "
            f"Daily P&L: {facts['daily_pnl_pct']}%. Alerts: {alert_txt}"
        )
        if facts["risk_level"] in ("ELEVATED", "CRITICAL"):
            suggestion = "[AI SUGGESTION] Consider reducing open exposure or lowering per-bot risk_per_trade_pct until drawdown recovers."
        return {"answer": answer, "facts": facts, "data_sources": sources, "suggestion": suggestion}

    # 2. Backtest / Overfitting / Robustness / Regimes
    if any(k in q for k in ("backtest", "overfit", "robust", "walk", "monte", "regime")):
        if not backtests:
            return {
                "answer": "No completed backtest runs found yet. Run a backtest in Backtest Center first.",
                "facts": {},
                "data_sources": ["BacktestRun"],
                "suggestion": "[AI SUGGESTION] Submit an approved strategy to Backtest Center to evaluate walk-forward & Monte Carlo robustness.",
            }
        latest_bt = backtests[0]
        m = json.loads(latest_bt.metrics_json or "{}")
        r = json.loads(latest_bt.robustness_json or "{}")
        a = json.loads(latest_bt.analytics_json or "{}")
        regimes = (a.get("regimes") or {}).get("regimes") or []
        weak_reg = min(regimes, key=lambda x: x.get("net_pnl", 0), default=None)
        sources = ["BacktestRun"]
        facts = {
            "backtest_id": latest_bt.id,
            "timeframe": latest_bt.timeframe,
            "net_pnl": m.get("net_pnl"),
            "win_rate": m.get("win_rate"),
            "profit_factor": m.get("profit_factor"),
            "max_drawdown_pct": m.get("max_drawdown_pct"),
            "robustness_score": r.get("score"),
            "robustness_grade": r.get("grade"),
        }
        warns = r.get("warnings") or []
        answer = (
            f"[FACT] Latest Backtest ({latest_bt.timeframe}, v{latest_bt.strategy_version}): "
            f"Net P&L ${facts['net_pnl']}, Win Rate {facts['win_rate']}%, Profit Factor {facts['profit_factor']}, "
            f"Max DD {facts['max_drawdown_pct']}%, Robustness {facts['robustness_score']}/100 (Grade {facts['robustness_grade']})."
        )
        if weak_reg:
            answer += f" Weakest market regime: {weak_reg['regime']} (${weak_reg['net_pnl']}, {weak_reg['win_rate']}% WR)."
        if warns:
            answer += " Warnings: " + "; ".join(warns[:3])
        if (facts["robustness_score"] or 0) < 60:
            suggestion = "[AI SUGGESTION] Robustness is below 60/100. Review parameter sensitivity and add a higher-timeframe trend filter as a new draft version."
        return {"answer": answer, "facts": facts, "data_sources": sources, "suggestion": suggestion}

    # 3. Daily / Weekly Performance Summary & Insights
    if any(k in q for k in ("summary", "daily", "weekly", "performance", "pnl", "win rate", "journal", "insight")):
        if not analytics_data:
            return {"answer": "No trading analytics available yet.", "facts": {}, "data_sources": [], "suggestion": None}
        summ = analytics_data.get("summary") or {}
        sources = ["Trade", "TradingAccount"]
        facts = {
            "total_trades": summ.get("total_trades", 0),
            "win_rate": summ.get("win_rate", 0.0),
            "net_pnl": summ.get("net_pnl", 0.0),
            "profit_factor": summ.get("profit_factor", 0.0),
            "sharpe_ratio": analytics_data.get("sharpe_ratio"),
            "fee_drag_pct": analytics_data.get("fee_drag_pct"),
        }
        ins_list = [i.get("message") for i in (analytics_data.get("insights") or [])]
        answer = (
            f"[FACT] Account Performance ({facts['total_trades']} closed trades): "
            f"Net P&L ${facts['net_pnl']}, Win Rate {facts['win_rate']}%, Profit Factor {facts['profit_factor']}, "
            f"Sharpe {facts['sharpe_ratio'] if facts['sharpe_ratio'] is not None else 'N/A (<5 trades)'}, "
            f"Fee Drag {facts['fee_drag_pct']}%. "
            + ("Insights: " + " ".join(ins_list) if ins_list else "")
        )
        return {"answer": answer, "facts": facts, "data_sources": sources, "suggestion": None}

    # 4. General Portfolio / Bot Overview fallback
    active_bots = [b for b in bots if b.status == "ACTIVE"]
    halted_bots = [b for b in bots if b.status == "HALTED"]
    sources = ["TradingAccount", "TradingBot", "Strategy", "BacktestRun"]
    facts = {
        "total_bots": len(bots),
        "active_bots": len(active_bots),
        "halted_bots": len(halted_bots),
        "strategies_count": len(strategies),
        "backtests_count": len(backtests),
        "closed_trades_count": len(trades),
    }
    answer = (
        f"[FACT] You have {len(strategies)} saved strategy(ies), {len(backtests)} backtest run(s), "
        f"{len(bots)} paper bot(s) ({len(active_bots)} ACTIVE, {len(halted_bots)} HALTED), and {len(trades)} closed paper trade(s). "
        f"Ask about 'portfolio risk', 'performance summary', 'latest backtest robustness', or select a bot to inspect specific signals."
    )
    return {"answer": answer, "facts": facts, "data_sources": sources, "suggestion": None}


def generate_evidence_recommendations(
    strategies: List[Strategy],
    trades: List[Trade],
    backtests: List[BacktestRun],
    account_risk: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Generate evidence-backed AI suggestions (never auto-applied)."""
    recs: List[Dict[str, Any]] = []
    if not strategies:
        return recs

    target_strat = strategies[0]
    if backtests:
        bt = backtests[0]
        m = json.loads(bt.metrics_json or "{}")
        r = json.loads(bt.robustness_json or "{}")
        max_dd = float(m.get("max_drawdown_pct", 0.0))
        pf = float(m.get("profit_factor", 0.0))
        score = int(r.get("score", 0))
        if max_dd > 10.0 or (pf < 1.0 and int(m.get("total_trades", 0)) >= 5):
            cfg = json.loads(target_strat.config_json)
            new_sl = max(0.5, round(float(cfg.get("sl_pct", 1.5)) * 0.8, 2))
            recs.append(
                {
                    "strategy_id": target_strat.id,
                    "title": f"Tighten Stop-Loss on '{target_strat.name}' ({cfg.get('sl_pct', 1.5)}% → {new_sl}%)",
                    "rationale": f"Latest backtest showed Max Drawdown {max_dd:.2f}% and Profit Factor {pf:.2f} (Robustness {score}/100). Tightening SL creates a new DRAFT version for your review & re-backtest.",
                    "evidence": {"backtest_id": bt.id, "max_drawdown_pct": max_dd, "profit_factor": pf, "robustness_score": score},
                    "suggested_patch": {"sl_pct": new_sl},
                }
            )
        if not cfg_has_htf(target_strat) and score < 70:
            recs.append(
                {
                    "strategy_id": target_strat.id,
                    "title": f"Add 1H Higher-Timeframe Trend Filter to '{target_strat.name}'",
                    "rationale": f"Backtest robustness score is {score}/100. Filtering entries with completed 1H candle trend can reduce counter-trend whipsaws.",
                    "evidence": {"backtest_id": bt.id, "robustness_score": score},
                    "suggested_patch": {"higher_timeframe_filter": "1h"},
                }
            )

    if account_risk and float(account_risk.get("drawdown_pct", 0.0)) >= 10.0:
        recs.append(
            {
                "strategy_id": target_strat.id,
                "title": "Reduce Per-Trade Risk Allocation to 0.5%",
                "rationale": f"Account drawdown is currently {account_risk.get('drawdown_pct')}% (Risk Score {account_risk.get('risk_score')}/100). Lowering risk_per_trade_pct reduces equity volatility.",
                "evidence": {"drawdown_pct": account_risk.get("drawdown_pct"), "risk_score": account_risk.get("risk_score")},
                "suggested_patch": {"risk_per_trade_pct": 0.5},
            }
        )

    return recs


def cfg_has_htf(strat: Strategy) -> bool:
    try:
        cfg = json.loads(strat.config_json)
        return bool(cfg.get("higher_timeframe_filter") or cfg.get("htf_rules"))
    except Exception:
        return False
