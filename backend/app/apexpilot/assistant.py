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
