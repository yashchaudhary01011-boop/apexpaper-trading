import os
import sys
from datetime import datetime, timezone
import pytest
from httpx import ASGITransport, AsyncClient

# Use an isolated in-memory/temp SQLite DB for tests
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_paper_trading.db"
os.environ["ENABLE_SIMULATED_FALLBACK"] = "true"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.database import Base, engine
from app.engine.execution import execution_engine
from app.main import app
from app.market_data.base import NormalizedTick
from app.market_data.manager import market_data_manager


@pytest.fixture(scope="session", autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()
    if os.path.exists("test_paper_trading.db"):
        os.remove("test_paper_trading.db")


def seed_fresh_tick(symbol: str = "BTC-USD", price: float = 95000.0):
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    tick = NormalizedTick(
        symbol=symbol,
        provider="test_feed",
        price=price,
        bid=price - 5.0,
        ask=price + 5.0,
        volume_24h=1_000_000_000.0,
        change_24h_pct=2.5,
        timestamp_ms=now_ms,
        is_live=True,
    )
    market_data_manager.latest_ticks[symbol] = tick
    return tick


@pytest.mark.asyncio
async def test_full_trading_lifecycle():
    seed_fresh_tick("BTC-USD", 95000.0)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Demo login
        res = await client.post("/api/auth/demo")
        assert res.status_code == 200
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. List accounts & reset to $100,000
        accs_res = await client.get("/api/accounts", headers=headers)
        assert accs_res.status_code == 200
        acc = accs_res.json()[0]
        acc_id = acc["id"]
        reset_res = await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 100000.0},
            headers=headers,
        )
        assert reset_res.status_code == 200
        assert reset_res.json()["balance"] == 100000.0

        # 3. Place a Market BUY order with SL and TP
        order_res = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.1,
                "leverage": 2.0,
                "stop_loss": 93000.0,
                "take_profit": 99000.0,
                "strategy_tag": "Breakout",
            },
            headers=headers,
        )
        assert order_res.status_code == 200
        order = order_res.json()
        assert order["status"] == "FILLED"
        assert order["fee_paid"] > 0
        assert order["slippage_cost"] > 0

        # 4. Verify open position
        pos_res = await client.get(f"/api/positions?account_id={acc_id}", headers=headers)
        assert pos_res.status_code == 200
        positions = pos_res.json()
        assert len(positions) == 1
        pos = positions[0]
        assert pos["symbol"] == "BTC-USD"
        assert pos["side"] == "LONG"
        assert pos["quantity"] == 0.1

        # 5. Place a Limit BUY order below market (should stay PENDING)
        lim_res = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 0.05,
                "limit_price": 90000.0,
            },
            headers=headers,
        )
        assert lim_res.status_code == 200
        lim_order = lim_res.json()
        assert lim_order["status"] == "PENDING"

        # Cancel pending limit order
        cancel_res = await client.delete(f"/api/orders/{lim_order['id']}", headers=headers)
        assert cancel_res.status_code == 200
        assert cancel_res.json()["status"] == "CANCELLED"

        # 6. Close position manually & verify Trade + Analytics + Journal
        close_res = await client.post(f"/api/positions/{pos['id']}/close", headers=headers)
        assert close_res.status_code == 200
        trade = close_res.json()
        assert trade["symbol"] == "BTC-USD"
        assert trade["close_reason"] == "MANUAL"

        # Update journal note
        j_res = await client.patch(
            f"/api/trades/{trade['id']}/journal",
            json={"notes": "Clean test execution", "rating": 5},
            headers=headers,
        )
        assert j_res.status_code == 200
        assert j_res.json()["notes"] == "Clean test execution"

        # Analytics check
        ana_res = await client.get(f"/api/analytics/{acc_id}", headers=headers)
        assert ana_res.status_code == 200
        ana = ana_res.json()
        assert ana["total_trades"] == 1
        assert len(ana["equity_curve"]) == 2


@pytest.mark.asyncio
async def test_stale_feed_rejection():
    # Set a stale tick (60 seconds old)
    stale_ms = int(datetime.now(timezone.utc).timestamp() * 1000) - 60_000
    market_data_manager.latest_ticks["ETH-USD"] = NormalizedTick(
        symbol="ETH-USD",
        provider="test_feed",
        price=3500.0,
        bid=3499.0,
        ask=3501.0,
        timestamp_ms=stale_ms,
        is_live=True,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/auth/demo")
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        accs = (await client.get("/api/accounts", headers=headers)).json()
        acc_id = accs[0]["id"]

        ord_res = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "ETH-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 1.0,
            },
            headers=headers,
        )
        assert ord_res.status_code == 503
        assert "stale" in ord_res.json()["detail"].lower()


@pytest.mark.asyncio
async def test_limit_order_and_sl_tp_triggers():
    seed_fresh_tick("SOL-USD", 200.0)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/auth/demo")
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        accs = (await client.get("/api/accounts", headers=headers)).json()
        acc_id = accs[0]["id"]
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 100000.0},
            headers=headers,
        )

        # Place Limit BUY at $190 with SL $180 and TP $220
        lim = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "SOL-USD",
                "side": "BUY",
                "order_type": "LIMIT",
                "quantity": 10.0,
                "limit_price": 190.0,
                "stop_loss": 180.0,
                "take_profit": 220.0,
            },
            headers=headers,
        )
        assert lim.status_code == 200
        assert lim.json()["status"] == "PENDING"

        # Simulate tick dropping so ask <= $190 (price=184, ask=189) -> should fill limit order
        tick_fill = seed_fresh_tick("SOL-USD", 184.0)
        await execution_engine.on_market_tick(tick_fill)

        pos_list = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()
        assert len(pos_list) == 1
        assert pos_list[0]["symbol"] == "SOL-USD"

        # Simulate tick rising so bid >= $220 (price=226, bid=221) -> should trigger Take Profit!
        tick_tp = seed_fresh_tick("SOL-USD", 226.0)
        await execution_engine.on_market_tick(tick_tp)

        pos_after = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()
        assert len(pos_after) == 0

        trades = (await client.get(f"/api/trades?account_id={acc_id}", headers=headers)).json()
        assert len(trades) == 1
        assert trades[0]["close_reason"] == "TAKE_PROFIT"
        assert trades[0]["net_pnl"] > 0


@pytest.mark.asyncio
async def test_admin_config_guard_and_trailing_stop_scale_in():
    seed_fresh_tick("BTC-USD", 95000.0)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Register non-admin user
        reg = await client.post(
            "/api/auth/register",
            json={
                "email": "nonadmin_p1@example.com",
                "username": "nonadmin_p1",
                "password": "Password123!",
            },
        )
        assert reg.status_code == 200
        user_token = reg.json()["access_token"]
        user_headers = {"Authorization": f"Bearer {user_token}"}

        # Non-admin cannot mutate global simulator config
        cfg_patch = await client.patch(
            "/api/config",
            json={"taker_fee_bps": 10.0},
            headers=user_headers,
        )
        assert cfg_patch.status_code == 403

        # Scale-in with trailing_stop_pct initializes trailing stop on existing position
        acc_id = (await client.get("/api/accounts", headers=user_headers)).json()[0]["id"]
        o1 = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.05,
            },
            headers=user_headers,
        )
        assert o1.status_code == 200

        o2 = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "BTC-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.05,
                "trailing_stop_pct": 2.0,
            },
            headers=user_headers,
        )
        assert o2.status_code == 200
        pos_list = (await client.get(f"/api/positions?account_id={acc_id}", headers=user_headers)).json()
        assert len(pos_list) == 1
        assert pos_list[0]["trailing_stop_pct"] == 2.0
        assert pos_list[0]["trailing_stop_price"] is not None

        # Partial close 50% of position (0.05 out of 0.10)
        partial_res = await client.post(
            f"/api/positions/{pos_list[0]['id']}/close",
            json={"quantity": 0.05},
            headers=user_headers,
        )
        assert partial_res.status_code == 200
        assert partial_res.json()["quantity"] == 0.05

        pos_after_partial = (
            await client.get(f"/api/positions?account_id={acc_id}", headers=user_headers)
        ).json()
        assert len(pos_after_partial) == 1
        assert abs(pos_after_partial[0]["quantity"] - 0.05) < 1e-6


@pytest.mark.asyncio
async def test_multi_asset_nse_inr_fx_normalization():
    seed_fresh_tick("USD-INR", 85.0)
    seed_fresh_tick("RELIANCE.NS", 1300.0)
    seed_fresh_tick("MCX-GOLD", 2650.0)
    seed_fresh_tick("EUR-USD", 1.05)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/auth/demo")
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        acc_id = (await client.get("/api/accounts", headers=headers)).json()[0]["id"]
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 100000.0},
            headers=headers,
        )

        # Buy 100 shares of RELIANCE.NS at ~₹1300 (INR 130,000 ≈ $1,529.41 USD)
        ord_res = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "RELIANCE.NS",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 100.0,
                "leverage": 1.0,
            },
            headers=headers,
        )
        assert ord_res.status_code == 200
        # 100 * 1300 = 130,000 > 50,000 partial fill threshold -> 60% filled (60 shares)
        assert ord_res.json()["status"] == "PARTIALLY_FILLED"
        pos = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()[0]
        assert pos["quantity"] == 60.0
        # Margin used for 60 shares (~INR 78,000 / 85) should be ~$921 USD, NOT INR 78,000!
        assert 850.0 < pos["margin_used"] < 1000.0

        # Verify all asset classes & Indian MCX INR futures are listed
        insts = (await client.get("/api/market/instruments")).json()
        classes = {i["asset_class"] for i in insts}
        symbols = {i["symbol"] for i in insts}
        assert {"crypto", "equity", "futures", "forex"}.issubset(classes)
        assert {"GOLD-MCX", "SILVER-MCX", "CRUDEOIL-MCX", "NATURALGAS-MCX", "COPPER-MCX"}.issubset(symbols)


@pytest.mark.asyncio
async def test_short_reversal_liquidation_and_drawdown_halt():
    seed_fresh_tick("ETH-USD", 3000.0)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post("/api/auth/demo")
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        acc_id = (await client.get("/api/accounts", headers=headers)).json()[0]["id"]
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 10000.0},
            headers=headers,
        )

        # 1. Open SHORT 2 ETH at ~$3000 with 10x leverage
        s_res = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "ETH-USD",
                "side": "SELL",
                "order_type": "MARKET",
                "quantity": 2.0,
                "leverage": 10.0,
            },
            headers=headers,
        )
        assert s_res.status_code == 200
        pos = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()[0]
        assert pos["side"] == "SHORT"
        assert pos["quantity"] == 2.0

        # 2. Reverse SHORT 2 -> LONG 1 by buying 3 ETH
        rev_res = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "ETH-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 3.0,
                "leverage": 10.0,
            },
            headers=headers,
        )
        assert rev_res.status_code == 200
        pos_rev = (await client.get(f"/api/positions?account_id={acc_id}", headers=headers)).json()[0]
        assert pos_rev["side"] == "LONG"
        assert pos_rev["quantity"] == 1.0

        # 3. Trigger Liquidation by dropping ETH below liquidation price
        liq_price = pos_rev["liquidation_price"]
        assert liq_price is not None
        tick_liq = seed_fresh_tick("ETH-USD", liq_price - 50.0)
        await execution_engine.on_market_tick(tick_liq)

        pos_after_liq = (
            await client.get(f"/api/positions?account_id={acc_id}", headers=headers)
        ).json()
        assert len(pos_after_liq) == 0

        # 4. Trigger max drawdown halt via account risk settings (max_drawdown_pct=1%)
        #    Reset with $10k, set max_drawdown_pct=1%, open & lose >1%
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 10000.0},
            headers=headers,
        )
        await client.patch(
            f"/api/accounts/{acc_id}",
            json={"max_drawdown_pct": 1.0, "daily_loss_limit_pct": 50.0},
            headers=headers,
        )
        seed_fresh_tick("ETH-USD", 3000.0)
        await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "ETH-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 1.0,
                "leverage": 1.0,
            },
            headers=headers,
        )
        # Drop ETH by $200 (-$200 = 2% drawdown > 1% max_drawdown_pct)
        seed_fresh_tick("ETH-USD", 2800.0)
        halt_ord = await client.post(
            "/api/orders",
            json={
                "account_id": acc_id,
                "symbol": "ETH-USD",
                "side": "BUY",
                "order_type": "MARKET",
                "quantity": 0.1,
                "leverage": 1.0,
            },
            headers=headers,
        )
        assert halt_ord.status_code == 403
        assert "drawdown" in halt_ord.json()["detail"].lower()

