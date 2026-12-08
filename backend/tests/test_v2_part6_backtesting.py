"""Part 6 Tests: Extended Metrics, Monte Carlo, Sensitivity, Market Regimes, CSV Export, Compare & Jobs."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.apexpilot.backtest_analytics import (
    classify_market_regimes,
    compute_extended_metrics,
    run_monte_carlo,
    run_parameter_sensitivity,
)
from app.apexpilot.backtester import _simulate_candles_slice
from app.market_data.base import NormalizedCandle


def _sample_trades() -> list[dict]:
    t0 = 1_700_000_000
    pnls = [150.0, -75.0, 220.0, 180.0, -90.0, 310.0, -60.0, 140.0, 200.0, -50.0]
    out = []
    for i, p in enumerate(pnls):
        out.append({
            "symbol": "BTC-USD",
            "side": "LONG" if i % 2 == 0 else "SHORT",
            "qty": 0.1,
            "entry_price": 50000.0,
            "exit_price": 50000.0 + p * 10,
            "entry_time": t0 + i * 3600,
            "exit_time": t0 + i * 3600 + 1800,
            "net_pnl": p,
            "fees": 5.0,
            "r_multiple": round(p / 100.0, 2),
            "close_reason": "TP" if p > 0 else "SL",
            "reason": "EMA crossover",
        })
    return out


def test_extended_metrics_and_small_sample_guard():
    trades = _sample_trades()
    curve = [{"time": t["exit_time"], "equity": 100000.0 + sum(x["net_pnl"] for x in trades[: i + 1])} for i, t in enumerate(trades)]
    ext = compute_extended_metrics(trades, 100000.0, curve)
    assert ext["total_trades"] == 10
    assert ext["net_pnl"] == pytest.approx(925.0)
    assert ext["sharpe_ratio"] is not None
    assert ext["sortino_ratio"] is not None
    assert ext["risk_of_ruin_pct"] is None  # <30 trades is statistically unreliable

    # Small sample (<5) must return None for Sharpe/Sortino
    small = compute_extended_metrics(trades[:2], 100000.0, curve[:2])
    assert small["sharpe_ratio"] is None
    assert small["sortino_ratio"] is None


def test_monte_carlo_reproducibility_and_regimes():
    trades = _sample_trades()
    mc1 = run_monte_carlo(trades, 100000.0, simulations=200, seed=123, ruin_drawdown_pct=15.0)
    mc2 = run_monte_carlo(trades, 100000.0, simulations=200, seed=123, ruin_drawdown_pct=15.0)
    assert mc1["equity_percentiles"] == mc2["equity_percentiles"]
    assert mc1["equity_percentiles"]["p5"] <= mc1["equity_percentiles"]["p50"] <= mc1["equity_percentiles"]["p95"]

    t0 = 1_700_000_000
    candles = [
        NormalizedCandle(symbol="BTC-USD", timeframe="1h", time=t0 + i * 3600 - 25 * 3600, open=100 + i * 0.5, high=102 + i * 0.5, low=99 + i * 0.5, close=101 + i * 0.5, volume=100.0)
        for i in range(45)
    ]
    reg = classify_market_regimes(candles, trades)
    assert len(reg["regimes"]) >= 1


def test_parameter_sensitivity_safeguard_and_grid():
    t0 = 1_700_000_000
    candles = [
        NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + i * 900, open=100 + i * 0.2, high=102 + i * 0.2, low=99 + i * 0.2, close=101 + i * 0.2, volume=100.0)
        for i in range(80)
    ]
    cfg = {"timeframe": "15m", "direction": "LONG", "buy_logic": "AND", "buy_conditions": [{"left": "close", "op": ">", "right": 0}], "sell_conditions": []}
    bad = run_parameter_sensitivity(lambda c, b: _simulate_candles_slice(c, "BTC-USD", b, 100000, 1, 1, 2, 5, 1.5), cfg, candles, [1, 2, 3, 4, 5, 6], [2, 3, 4, 5, 6], max_combinations=25)
    assert "error" in bad

    good = run_parameter_sensitivity(lambda c, b: _simulate_candles_slice(c, "BTC-USD", b, 100000, 1, 1, 2, 5, 1.5), cfg, candles, [1.0, 1.5], [2.0, 3.0], max_combinations=25)
    assert len(good["cells"]) == 4
    assert good["auto_deployed"] is False


@pytest.mark.asyncio
async def test_part6_backtest_api_lifecycle_csv_compare_and_isolation():
    uid_a, uid_b = str(uuid.uuid4()), str(uuid.uuid4())
    tag = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as db:
        for uid, pfx in ((uid_a, "bt_a"), (uid_b, "bt_b")):
            db.add(
                User(
                    id=uid,
                    email=f"{pfx}_{tag}@example.com",
                    username=f"{pfx}_{tag}",
                    hashed_password=hash_password("StrongPass123!"),
                    is_active=True,
                    is_admin=False,
                    role="USER",
                    beta_status="APPROVED",
                )
            )
        await db.commit()
    hdr_a = {"Authorization": f"Bearer {create_access_token(uid_a)}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token(uid_b)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Create strategy
        s_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr_a,
            json={
                "name": "Part6 BT Strat",
                "config": {"timeframe": "15m", "direction": "LONG", "buy_conditions": [{"left": "close", "op": ">", "right": 0}], "sell_conditions": [], "sl_pct": 1.5, "tp_pct": 3.0},
                "auto_create_bot": False,
            },
        )
        sid = s_res.json()["strategy"]["id"]

        # Run 2 backtests
        bt1 = await client.post("/api/apexpilot/backtest", headers=hdr_a, json={"strategy_id": sid, "symbols": ["BTC-USD"], "timeframe": "15m", "lookback_days": 30})
        assert bt1.status_code == 200, bt1.text
        id1 = bt1.json()["id"]

        bt2 = await client.post("/api/apexpilot/backtest", headers=hdr_a, json={"strategy_id": sid, "symbols": ["ETH-USD"], "timeframe": "15m", "lookback_days": 30, "spread_bps": 5.0})
        assert bt2.status_code == 200
        id2 = bt2.json()["id"]

        # User B isolation
        assert (await client.get(f"/api/apexpilot/backtests/{id1}", headers=hdr_b)).status_code == 404

        # Trades, CSV, Monte Carlo, Compare, Cancel
        tr = await client.get(f"/api/apexpilot/backtests/{id1}/trades", headers=hdr_a)
        assert tr.status_code == 200

        csv_r = await client.get(f"/api/apexpilot/backtests/{id1}/export-csv", headers=hdr_a)
        assert csv_r.status_code == 200
        assert "trade_id,strategy_version" in csv_r.text

        mc_r = await client.post(f"/api/apexpilot/backtests/{id1}/monte-carlo", headers=hdr_a, json={"simulations": 100, "seed": 7, "ruin_drawdown_pct": 20.0, "method": "reshuffle"})
        assert mc_r.status_code == 200
        assert mc_r.json()["simulations"] == 100

        cmp_r = await client.post("/api/apexpilot/backtests/compare", headers=hdr_a, json={"backtest_ids": [id1, id2]})
        assert cmp_r.status_code == 200
        assert len(cmp_r.json()["runs"]) == 2
        assert len(cmp_r.json()["assumption_warnings"]) >= 1
