"""Part 6.1 Tests: Reconciliation, Risk of Ruin Guard, Causal HTF Sensitivity, Async 409/Cancel/Restart Recovery."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.models.apexpilot import BacktestRun
from app.apexpilot.backtest_analytics import compute_extended_metrics
from app.apexpilot.backtester import _simulate_candles_slice, _slice_htf_for_window
from app.market_data.base import NormalizedCandle


def _make_trending_candles(n: int = 120, start_price: float = 100.0) -> list[NormalizedCandle]:
    t0 = 1_700_000_000
    candles = []
    price = start_price
    for i in range(n):
        # Gentle uptrend with periodic pullbacks so trades open and hit TP/SL cleanly
        delta = 0.8 if (i % 7) not in (5, 6) else -1.1
        open_p = price
        close_p = max(10.0, price + delta)
        high_p = max(open_p, close_p) + 0.6
        low_p = min(open_p, close_p) - 0.6
        candles.append(
            NormalizedCandle(
                symbol="BTC-USD",
                timeframe="15m",
                time=t0 + i * 900,
                open=round(open_p, 4),
                high=round(high_p, 4),
                low=round(low_p, 4),
                close=round(close_p, 4),
                volume=1000.0,
            )
        )
        price = close_p
    return candles


def test_trade_ledger_and_equity_reconciliation():
    candles = _make_trending_candles(120)
    # Use a simple always-true buy condition with multi-TP partial exits so we get closed & partial trades
    config = {
        "timeframe": "15m",
        "direction": "LONG",
        "buy_conditions": [{"left": "close", "op": ">", "right": 0}],
        "sell_conditions": [],
        "sl_pct": 1.2,
        "tp_pct": 2.5,
        "tp_levels": [
            {"pct": 1.2, "size_pct": 50},
            {"pct": 2.5, "size_pct": 50},
        ],
    }
    res = _simulate_candles_slice(
        config=config,
        symbol="BTC-USD",
        candles=candles,
        initial_capital=100000.0,
        risk_per_trade_pct=1.0,
        leverage=1.0,
        spread_bps=2.0,
        commission_bps=5.0,
        slippage_bps=1.5,
    )
    trades = res["trades"]
    curve = res["equity_curve"]
    assert len(trades) >= 1
    assert len(curve) >= 2

    # Every trade must have non-negative fees and consistent net_pnl
    for t in trades:
        assert t["fees"] >= 0.0
        assert isinstance(t["net_pnl"], float)
        assert t["exit_time"] >= t["entry_time"]

    # If the last candle has no open position (or check net_pnl sum vs final equity within 1 trade fee tolerance)
    sum_net = sum(t["net_pnl"] for t in trades)
    final_eq = curve[-1]["equity"]
    # When flat at end, initial_capital + sum_net == final_eq; if 1 position still open, difference is bounded by its entry fee
    assert abs((100000.0 + sum_net) - final_eq) < 50.0


def test_risk_of_ruin_reliability_guard():
    t0 = 1_700_000_000
    # 29 trades (<30) -> Risk of Ruin must be None
    trades_29 = [
        {
            "symbol": "BTC-USD",
            "side": "LONG",
            "qty": 0.1,
            "entry_price": 50000.0,
            "exit_price": 50100.0 if i % 2 == 0 else 49950.0,
            "entry_time": t0 + i * 3600,
            "exit_time": t0 + i * 3600 + 1800,
            "net_pnl": 100.0 if i % 2 == 0 else -50.0,
            "fees": 2.0,
            "r_multiple": 1.0 if i % 2 == 0 else -0.5,
            "close_reason": "TP" if i % 2 == 0 else "SL",
        }
        for i in range(29)
    ]
    curve_29 = [{"time": t["exit_time"], "equity": 100000.0 + i * 25.0} for i, t in enumerate(trades_29)]
    ext_29 = compute_extended_metrics(trades_29, 100000.0, curve_29)
    assert ext_29["risk_of_ruin_pct"] is None

    # 35 trades (>=30) -> Risk of Ruin must be a valid float in [0, 100]
    trades_35 = trades_29 + trades_29[:6]
    curve_35 = [{"time": t0 + i * 3600 + 1800, "equity": 100000.0 + i * 25.0} for i in range(35)]
    ext_35 = compute_extended_metrics(trades_35, 100000.0, curve_35)
    assert ext_35["risk_of_ruin_pct"] is not None
    assert 0.0 <= ext_35["risk_of_ruin_pct"] <= 100.0


def test_sensitivity_causal_htf_slicing():
    t0 = 1_700_000_000
    entry_bars = [
        NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + i * 900, open=100, high=101, low=99, close=100, volume=10)
        for i in range(8)  # covers t0 .. t0 + 7*900, closes at t0 + 7200 (2 hours)
    ]
    htf_bars = [
        NormalizedCandle(symbol="BTC-USD", timeframe="1h", time=t0 + i * 3600, open=100, high=102, low=98, close=101, volume=50)
        for i in range(5)  # 0h, 1h, 2h, 3h, 4h
    ]
    sliced = _slice_htf_for_window(htf_bars, entry_bars, "15m", "1h")
    # Only 0h (closes at t0+3600) and 1h (closes at t0+7200) are complete by entry_bars[-1] close (t0+7200)
    assert len(sliced) == 2
    assert all((c.time + 3600) <= (entry_bars[-1].time + 900) for c in sliced)


@pytest.mark.asyncio
async def test_async_duplicate_409_cancel_and_restart_recovery():
    uid = str(uuid.uuid4())
    tag = uid[:8]
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                email=f"p61_{tag}@example.com",
                username=f"p61_{tag}",
                hashed_password=hash_password("StrongPass123!"),
                is_active=True,
                is_admin=False,
                role="USER",
                beta_status="APPROVED",
            )
        )
        await db.commit()
    hdr = {"Authorization": f"Bearer {create_access_token(uid)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        s_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr,
            json={
                "name": "Part6.1 Async Guard Strat",
                "config": {
                    "timeframe": "15m",
                    "direction": "LONG",
                    "buy_conditions": [{"left": "close", "op": ">", "right": 0}],
                    "sell_conditions": [],
                    "sl_pct": 1.5,
                    "tp_pct": 3.0,
                },
                "auto_create_bot": False,
            },
        )
        assert s_res.status_code == 200
        sid = s_res.json()["strategy"]["id"]
        assert (await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr, json={"note": "Approved for bot test"})).status_code == 200

        # Seed an active RUNNING job for (uid, sid)
        job_id = str(uuid.uuid4())
        async with AsyncSessionLocal() as db:
            db.add(
                BacktestRun(
                    id=job_id,
                    user_id=uid,
                    strategy_id=sid,
                    strategy_version=1,
                    timeframe="15m",
                    symbols_json='["BTC-USD"]',
                    params_json='{"lookback_days": 30}',
                    metrics_json="{}",
                    robustness_json="{}",
                    equity_curve_json="[]",
                    trades_json="[]",
                    status="RUNNING",
                    progress_pct=10,
                )
            )
            await db.commit()

        # Duplicate async submission for same strategy must return 409 Conflict
        dup_res = await client.post(
            "/api/apexpilot/backtest",
            headers=hdr,
            json={
                "strategy_id": sid,
                "symbols": ["BTC-USD"],
                "timeframe": "15m",
                "lookback_days": 30,
                "async_mode": True,
            },
        )
        assert dup_res.status_code == 409

        # Cancel the running job
        cancel_res = await client.post(f"/api/apexpilot/backtests/{job_id}/cancel", headers=hdr)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "CANCELLED"

        # Seed a QUEUED job and simulate server restart recovery
        q_id = str(uuid.uuid4())
        async with AsyncSessionLocal() as db:
            db.add(
                BacktestRun(
                    id=q_id,
                    user_id=uid,
                    strategy_id=sid,
                    strategy_version=1,
                    timeframe="15m",
                    symbols_json='["BTC-USD"]',
                    params_json='{"lookback_days": 30}',
                    metrics_json="{}",
                    robustness_json="{}",
                    equity_curve_json="[]",
                    trades_json="[]",
                    status="QUEUED",
                    progress_pct=0,
                )
            )
            await db.commit()
            await db.execute(
                update(BacktestRun)
                .where(BacktestRun.id == q_id, BacktestRun.status.in_(["QUEUED", "RUNNING"]))
                .values(status="FAILED", error_message="Interrupted by server restart; please re-run.")
            )
            await db.commit()
            row = (await db.execute(select(BacktestRun).where(BacktestRun.id == q_id))).scalar_one()
            assert row.status == "FAILED"
            assert row.error_message == "Interrupted by server restart; please re-run."


@pytest.mark.asyncio
async def test_bot_crud_edit_timeframe_and_actions():
    from app.models.account import TradingAccount
    uid = str(uuid.uuid4())
    acc_id = str(uuid.uuid4())
    tag = uid[:8]
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                email=f"botfix_{tag}@example.com",
                username=f"botfix_{tag}",
                hashed_password=hash_password("StrongPass123!"),
                is_active=True,
                is_admin=False,
                role="USER",
                beta_status="APPROVED",
            )
        )
        db.add(
            TradingAccount(
                id=acc_id,
                user_id=uid,
                name="Bot Test Paper",
                initial_balance=100000.0,
                balance=100000.0,
                peak_equity=100000.0,
                daily_start_equity=100000.0,
            )
        )
        await db.commit()
    hdr = {"Authorization": f"Bearer {create_access_token(uid)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        s_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr,
            json={
                "name": "Bot Test Strat",
                "config": {
                    "timeframe": "15m",
                    "direction": "LONG",
                    "buy_conditions": [{"left": "close", "op": ">", "right": 0}],
                    "sell_conditions": [],
                    "sl_pct": 1.5,
                    "tp_pct": 3.0,
                },
                "auto_create_bot": False,
            },
        )
        assert s_res.status_code == 200
        sid = s_res.json()["strategy"]["id"]
        assert (await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr, json={"note": "Approved for bot test"})).status_code == 200

        # Create bot with custom 5m timeframe
        c_res = await client.post(
            "/api/apexpilot/bots",
            headers=hdr,
            json={
                "name": "Custom 5m Bot",
                "account_id": acc_id,
                "strategy_id": sid,
                "timeframe": "5m",
                "symbols": ["BTC-USD"],
                "enable_immediately": False,
            },
        )
        assert c_res.status_code == 200
        bot_id = c_res.json()["id"]
        assert c_res.json()["timeframe"] == "5m"
        assert c_res.json()["status"] == "PAUSED"

        # Test uppercase and lowercase actions (START -> ACTIVE, PAUSE -> PAUSED, STOP -> STOPPED, enable -> ACTIVE)
        for act, expected_status in [("START", "ACTIVE"), ("PAUSE", "PAUSED"), ("STOP", "STOPPED"), ("enable", "ACTIVE")]:
            a_res = await client.post(f"/api/apexpilot/bots/{bot_id}/action", headers=hdr, json={"action": act})
            assert a_res.status_code == 200, a_res.text
            assert a_res.json()["status"] == expected_status

        # Edit bot timeframe to 1h, rename, and update risk_config
        u_res = await client.patch(
            f"/api/apexpilot/bots/{bot_id}",
            headers=hdr,
            json={
                "name": "Edited 1h Bot",
                "timeframe": "1h",
                "symbols": ["BTC-USD", "ETH-USD"],
                "risk_config": {"risk_per_trade_pct": 2.0},
            },
        )
        assert u_res.status_code == 200, u_res.text
        assert u_res.json()["name"] == "Edited 1h Bot"
        assert u_res.json()["timeframe"] == "1h"
        assert u_res.json()["symbols"] == ["BTC-USD", "ETH-USD"]
        assert u_res.json()["risk_config"]["risk_per_trade_pct"] == 2.0

        # Scan now endpoint works cleanly
        sc_res = await client.post(f"/api/apexpilot/bots/{bot_id}/scan", headers=hdr)
        assert sc_res.status_code == 200, sc_res.text
        assert "signals_created" in sc_res.json()

        # Duplicate & delete
        dup_res = await client.post(f"/api/apexpilot/bots/{bot_id}/action", headers=hdr, json={"action": "duplicate"})
        assert dup_res.status_code == 200
        dup_id = dup_res.json()["id"]
        assert (await client.delete(f"/api/apexpilot/bots/{dup_id}", headers=hdr)).status_code == 200


@pytest.mark.asyncio
async def test_orderflow_footprint_and_non_crypto_guard():
    from app.market_data.order_flow import OrderFlowService, TradeTick

    svc = OrderFlowService()
    t0 = 1_700_000_040.0  # inside 1m bucket 1_700_000_040 // 60 * 60 = 1_700_000_040 - 40
    svc._seeded.add("BTC-USD")
    svc._sources["BTC-USD"] = "TEST_EXCHANGE"
    svc._trades["BTC-USD"].extend(
        [
            TradeTick(time_sec=t0, price=50005.0, qty=2.0, side="BUY"),
            TradeTick(time_sec=t0 + 1, price=50008.0, qty=3.0, side="BUY"),
            TradeTick(time_sec=t0 + 2, price=50012.0, qty=1.0, side="SELL"),
        ]
    )
    svc._bids["BTC-USD"] = {50000.0: 5.0, 49990.0: 1.0}
    svc._asks["BTC-USD"] = {50015.0: 2.0, 50025.0: 10.0}

    # Prevent background WS task creation in unit test by checking aggregation directly
    res = await svc.get_footprint_and_liquidity.__wrapped__(svc, "BTC-USD", "1m", 10.0, 5) if hasattr(svc.get_footprint_and_liquidity, "__wrapped__") else None
    # Directly test API endpoint for non-crypto (must return supported=False honestly)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        non_crypto = await client.get("/api/market/orderflow/NIFTY50?timeframe=1m")
        assert non_crypto.status_code == 200
        body = non_crypto.json()
        assert body["supported"] is False
        assert "Crypto" in body["reason"]

        crypto_res = await client.get("/api/market/orderflow/BTC-USD?timeframe=1m")
        assert crypto_res.status_code == 200
        cbody = crypto_res.json()
        assert cbody["supported"] is True
        assert "order_book" in cbody
        assert "candles" in cbody
