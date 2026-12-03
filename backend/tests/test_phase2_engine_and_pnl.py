import os
import sys
from datetime import datetime, timezone
import pytest
from httpx import ASGITransport, AsyncClient

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_paper_trading.db"
os.environ["ENABLE_SIMULATED_FALLBACK"] = "true"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import Base, engine
from app.engine.execution import execution_engine
from app.engine.pnl import compute_account_metrics, compute_position_metrics_at
from app.main import app
from app.market_data.base import NormalizedTick
from app.market_data.manager import market_data_manager
from app.models.account import TradingAccount
from app.models.position import Position


def seed_tick(symbol: str, price: float, spread: float = 2.0):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    tick = NormalizedTick(
        symbol=symbol,
        provider="test_feed",
        price=price,
        bid=price - spread / 2.0,
        ask=price + spread / 2.0,
        volume_24h=1_000_000.0,
        change_24h_pct=1.0,
        timestamp_ms=now_ms,
        is_live=True,
    )
    market_data_manager.latest_ticks[symbol] = tick
    return tick


@pytest.mark.asyncio
async def test_pnl_and_margin_formulas_unit():
    seed_tick("BTC-USD", 52000.0)
    acc = TradingAccount(
        user_id="u1",
        name="Test",
        initial_balance=100000.0,
        balance=100000.0,
        peak_equity=100000.0,
        daily_start_equity=100000.0,
        default_leverage=2.0,
    )
    pos_long = Position(
        account_id="a1",
        symbol="BTC-USD",
        side="LONG",
        quantity=1.0,
        avg_entry_price=50000.0,
        leverage=2.0,
        margin_used=25000.0,
    )
    upnl, upnl_pct, liq = compute_position_metrics_at(pos_long, 52000.0, maintenance_margin_pct=5.0)
    assert upnl == 2000.0
    assert upnl_pct == 8.0  # 2000 / 25000 * 100
    assert liq == pytest.approx(27500.0)

    metrics = compute_account_metrics(acc, [pos_long], market_data_manager.latest_ticks)
    assert metrics["equity"] == 102000.0
    assert metrics["unrealized_pnl"] == 2000.0
    assert metrics["margin_used"] == 25000.0
    assert metrics["buying_power"] == (102000.0 - 25000.0) * 2.0
    assert metrics["daily_pnl"] == 2000.0
    assert metrics["daily_pnl_pct"] == 2.0

    # Short formula
    pos_short = Position(
        account_id="a1",
        symbol="BTC-USD",
        side="SHORT",
        quantity=1.0,
        avg_entry_price=50000.0,
        leverage=2.0,
        margin_used=25000.0,
    )
    upnl_s, upnl_pct_s, liq_s = compute_position_metrics_at(pos_short, 48000.0, maintenance_margin_pct=5.0)
    assert upnl_s == 2000.0
    assert upnl_pct_s == 8.0
    assert liq_s == pytest.approx(72500.0)


@pytest.mark.asyncio
async def test_scale_in_stop_order_stop_limit_and_trailing_stop():
    seed_tick("BTC-USD", 60000.0, spread=2.0)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = (await client.post("/api/auth/demo")).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        acc_id = (await client.get("/api/accounts", headers=headers)).json()[0]["id"]
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 100000.0},
            headers=headers,
        )

        # 1. Scale-in: Buy 0.1 @ ~60000, then Buy 0.1 @ ~62000 -> avg entry ~61000
        o1 = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.1,
                "leverage": 2.0,
            },
            headers=headers,
        )
        assert o1.status_code == 200
        p1 = o1.json()["avg_fill_price"]

        seed_tick("BTC-USD", 62000.0, spread=2.0)
        o2 = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.1,
                "leverage": 2.0,
                "trailing_stop_pct": 5.0,
            },
            headers=headers,
        )
        assert o2.status_code == 200
        p2 = o2.json()["avg_fill_price"]

        pos = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()[0]
        assert pos["quantity"] == 0.2
        assert abs(pos["avg_entry_price"] - (p1 + p2) / 2.0) < 0.01

        # 2. Trailing Stop: move price up to 70000 (high water), then drop 6% to 65800 -> should trigger!
        await execution_engine.on_market_tick(seed_tick("BTC-USD", 70000.0, spread=2.0))
        pos_up = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()[0]
        assert pos_up["trailing_stop_price"] > 66000.0

        await execution_engine.on_market_tick(seed_tick("BTC-USD", 65000.0, spread=2.0))
        pos_after_ts = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()
        assert len(pos_after_ts) == 0

        trades = (await client.get(f"/api/trades?account_id={acc_id}", headers=headers)).json()
        assert trades[0]["close_reason"] == "TRAILING_STOP"
        assert trades[0]["net_pnl"] > 0

        # 3. STOP order & STOP_LIMIT order
        seed_tick("BTC-USD", 65000.0, spread=2.0)
        stop_ord = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "STOP",
                "quantity": 0.1,
                "stop_price": 66000.0,
            },
            headers=headers,
        )
        assert stop_ord.status_code == 200
        assert stop_ord.json()["status"] == "PENDING"

        sl_ord = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "SELL",
                "order_type": "STOP_LIMIT",
                "quantity": 0.1,
                "stop_price": 64000.0,
                "limit_price": 63500.0,
            },
            headers=headers,
        )
        assert sl_ord.status_code == 200
        assert sl_ord.json()["status"] == "PENDING"

        # Trigger STOP BUY at 66100
        await execution_engine.on_market_tick(seed_tick("BTC-USD", 66100.0, spread=2.0))
        orders = (await client.get(f"/api/orders?account_id={acc_id}", headers=headers)).json()
        stop_filled = next(o for o in orders if o["id"] == stop_ord.json()["id"])
        assert stop_filled["status"] == "FILLED"

        # Trigger STOP_LIMIT SELL at 63800 (<= stop 64000, >= limit 63500) -> fills & preserves STOP_LIMIT type!
        await execution_engine.on_market_tick(seed_tick("BTC-USD", 63800.0, spread=2.0))
        orders2 = (await client.get(f"/api/orders?account_id={acc_id}", headers=headers)).json()
        sl_filled = next(o for o in orders2 if o["id"] == sl_ord.json()["id"])
        assert sl_filled["status"] == "FILLED"
        assert sl_filled["order_type"] == "STOP_LIMIT"
        assert sl_filled["is_triggered"] is True


@pytest.mark.asyncio
async def test_daily_loss_limit_circuit_breaker():
    seed_tick("BTC-USD", 50000.0, spread=2.0)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = (await client.post("/api/auth/demo")).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        acc_id = (await client.get("/api/accounts", headers=headers)).json()[0]["id"]
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 10000.0},
            headers=headers,
        )
        await client.patch(
            f"/api/accounts/{acc_id}",
            json={"daily_loss_limit_pct": 2.0, "max_drawdown_pct": 50.0},
            headers=headers,
        )

        # Buy 0.1 BTC ($5000 notional) -> drop 5% to $47500 -> -$250 (-2.5% daily loss > 2%)
        await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.1,
                "leverage": 1.0,
            },
            headers=headers,
        )
        seed_tick("BTC-USD", 47500.0, spread=2.0)
        blocked = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.01,
                "leverage": 1.0,
            },
            headers=headers,
        )
        assert blocked.status_code == 403
        assert "daily loss" in blocked.json()["detail"].lower()
