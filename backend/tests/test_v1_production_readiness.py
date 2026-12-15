import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.apexpilot.bot_runner import bot_runner
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models.apexpilot import TradingBot
from tests.test_apexpilot import seed_candles_for_ema_cross


@pytest.mark.asyncio
async def test_user_isolation_and_auth_guards():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Unauthenticated private endpoints must reject with 401/403
        unauth = await client.get("/api/accounts")
        assert unauth.status_code in (401, 403)

        # Register two distinct users using closed-beta invite
        from app.models.beta import BetaInvite
        async with AsyncSessionLocal() as db:
            db.add(BetaInvite(code="ISO-TEST-1", max_uses=5))
            await db.commit()

        r1 = await client.post(
            "/api/auth/register",
            json={"email": "iso_a@test.com", "username": "iso_user_a", "password": "Password123!", "invite_code": "ISO-TEST-1"},
        )
        if r1.status_code != 200:
            r1 = await client.post("/api/auth/login", json={"username_or_email": "iso_user_a", "password": "Password123!"})
        t1 = r1.json()["access_token"]
        h1 = {"Authorization": f"Bearer {t1}"}
        acc1 = (await client.get("/api/accounts", headers=h1)).json()[0]["id"]

        r2 = await client.post(
            "/api/auth/register",
            json={"email": "iso_b@test.com", "username": "iso_user_b", "password": "Password123!", "invite_code": "ISO-TEST-1"},
        )
        if r2.status_code != 200:
            r2 = await client.post("/api/auth/login", json={"username_or_email": "iso_user_b", "password": "Password123!"})
        t2 = r2.json()["access_token"]
        h2 = {"Authorization": f"Bearer {t2}"}

        # User B must NOT be able to read or mutate User A's account/orders/positions/config
        assert (await client.get(f"/api/orders?account_id={acc1}", headers=h2)).status_code == 404
        assert (await client.get(f"/api/positions?account_id={acc1}", headers=h2)).status_code == 404
        assert (await client.patch(f"/api/accounts/{acc1}", json={"name": "Hacked"}, headers=h2)).status_code == 404
        assert (await client.patch("/api/config", json={"taker_fee_bps": 0.0}, headers=h2)).status_code == 403


@pytest.mark.asyncio
async def test_multi_bot_no_duplicate_signals_and_backtest_honesty():
    seed_candles_for_ema_cross("BTC-USD", "15m")
    seed_candles_for_ema_cross("ETH-USD", "15m")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tok = (await client.post("/api/auth/demo")).json()["access_token"]
        hdr = {"Authorization": f"Bearer {tok}"}
        acc_id = (await client.get("/api/accounts", headers=hdr)).json()[0]["id"]
        await client.post(f"/api/accounts/{acc_id}/reset", json={"starting_balance": 100000.0}, headers=hdr)

        pb = (await client.get("/api/apexpilot/prebuilt", headers=hdr)).json()[0]
        s_res = await client.post(
            "/api/apexpilot/strategies",
            json={
                "name": pb["name"],
                "description": pb["description"],
                "config": pb["config"],
                "explanation_en": "test",
                "explanation_hi": "test",
                "auto_create_bot": False,
            },
            headers=hdr,
        )
        strat_id = s_res.json()["strategy"]["id"]
        assert (await client.post(f"/api/apexpilot/strategies/{strat_id}/approve", json={"note": "Approved"}, headers=hdr)).status_code == 200

        b1 = (
            await client.post(
                "/api/apexpilot/bots",
                json={
                    "name": "Concurrent Bot 1",
                    "account_id": acc_id,
                    "strategy_id": strat_id,
                    "symbols": ["BTC-USD"],
                    "timeframe": "15m",
                    "enable_immediately": True,
                },
                headers=hdr,
            )
        ).json()
        b2 = (
            await client.post(
                "/api/apexpilot/bots",
                json={
                    "name": "Concurrent Bot 2",
                    "account_id": acc_id,
                    "strategy_id": strat_id,
                    "symbols": ["ETH-USD"],
                    "timeframe": "15m",
                    "enable_immediately": True,
                },
                headers=hdr,
            )
        ).json()

        # First evaluation generates signals; immediate second evaluation must NOT duplicate on same bar
        async with AsyncSessionLocal() as db:
            bot_objs = (
                await db.execute(select(TradingBot).where(TradingBot.id.in_([b1["id"], b2["id"]])))
            ).scalars().all()
            first_count = 0
            for b in bot_objs:
                first_count += len(await bot_runner.evaluate_bot(db, b))
            await db.commit()
            second_count = 0
            for b in bot_objs:
                second_count += len(await bot_runner.evaluate_bot(db, b))
            await db.commit()
            assert first_count >= 2
            assert second_count == 0

        # Backtest must report genuine coverage metadata and never claim synthetic extension
        bt = (
            await client.post(
                "/api/apexpilot/backtest",
                json={"strategy_id": strat_id, "symbols": ["BTC-USD"], "timeframe": "1d", "lookback_days": 365},
                headers=hdr,
            )
        ).json()
        assert "1Y_HISTORICAL_EXTENDED" not in bt.get("data_source", "")
        assert bt.get("bars_analyzed", 0) >= 35
        assert "actual_days_covered" in bt
