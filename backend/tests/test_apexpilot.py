import os
import sys
from datetime import datetime, timezone
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_paper_trading.db"
os.environ["ENABLE_SIMULATED_FALLBACK"] = "true"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.apexpilot.bot_runner import bot_runner
from app.core.database import AsyncSessionLocal
from app.main import app
from app.market_data.base import NormalizedCandle, NormalizedTick
from app.market_data.manager import market_data_manager
from app.models.apexpilot import TradingBot


def seed_candles_for_ema_cross(symbol: str = "BTC-USD", timeframe: str = "15m"):
    """Create deterministic candles where EMA 9 crosses above EMA 21 on the final bar."""
    now = int(datetime.now(timezone.utc).timestamp())
    base_ts = now - (now % 900) - 60 * 900
    candles = []
    # 58 bars downtrend so EMA9 < EMA21, then 2 bars sharp uptrend so EMA9 crosses above EMA21 on final bar
    price = 60000.0
    for i in range(60):
        if i < 58:
            price -= 40.0
        else:
            price += 800.0
        candles.append(
            NormalizedCandle(
                symbol=symbol,
                timeframe=timeframe,
                time=base_ts + i * 900,
                open=price - 10,
                high=price + 20,
                low=price - 20,
                close=price,
                volume=100.0,
            )
        )
    market_data_manager._candle_cache[f"{symbol}:{timeframe}"] = candles
    market_data_manager.latest_ticks[symbol] = NormalizedTick(
        symbol=symbol,
        provider="test_feed",
        price=price,
        bid=price - 1.0,
        ask=price + 1.0,
        volume_24h=1_000_000.0,
        change_24h_pct=1.5,
        timestamp_ms=int(datetime.now(timezone.utc).timestamp() * 1000),
        is_live=True,
        feed_status="LIVE",
    )


@pytest.mark.asyncio
async def test_apexpilot_full_e2e_workflow():
    seed_candles_for_ema_cross("BTC-USD", "15m")
    seed_candles_for_ema_cross("ETH-USD", "15m")
    seed_candles_for_ema_cross("SOL-USD", "15m")

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Pre-built strategies (must be 15)
        pb = await client.get("/api/apexpilot/prebuilt")
        assert pb.status_code == 200
        assert len(pb.json()) == 15

        # 2. Auth
        token = (await client.post("/api/auth/demo")).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        acc_id = (await client.get("/api/accounts", headers=headers)).json()[0]["id"]
        await client.post(
            f"/api/accounts/{acc_id}/reset",
            json={"starting_balance": 100000.0},
            headers=headers,
        )

        # 3. Parse vague prompt -> needs clarification
        vague = await client.post(
            "/api/apexpilot/ai/parse",
            json={"prompt": "make me a profitable bot"},
            headers=headers,
        )
        assert vague.status_code == 200
        assert vague.json()["needs_clarification"] is True

        # 4. Parse Hinglish strategy prompt
        parsed_res = await client.post(
            "/api/apexpilot/ai/parse",
            json={
                "prompt": "Jab EMA 9 EMA 21 ko upar cross kare aur RSI 50 se upar ho toh buy karo, 15m timeframe par, SL 1.5% TP 3%",
                "strategy_name": "Hinglish Momentum Bot",
            },
            headers=headers,
        )
        assert parsed_res.status_code == 200
        p = parsed_res.json()
        assert p["is_valid"] is True
        assert p["config"]["timeframe"] == "15m"
        assert p["config"]["sl_pct"] == 1.5
        assert p["config"]["tp_pct"] == 3.0
        assert "kaam karti hai" in p["explanation_hi"]

        # 5. Confirm & Auto-create Strategy + Bot
        created = await client.post(
            "/api/apexpilot/strategies",
            json={
                "name": p["name"],
                "source_prompt": "Hinglish test",
                "config": p["config"],
                "explanation_en": p["explanation_en"],
                "explanation_hi": p["explanation_hi"],
                "auto_create_bot": True,
                "account_id": acc_id,
                "symbols": ["BTC-USD", "ETH-USD", "SOL-USD"],
            },
            headers=headers,
        )
        assert created.status_code == 200
        strat = created.json()["strategy"]
        bot = created.json()["bot"]
        assert bot is not None
        assert strat["version"] == 1

        # 6. Strategy DNA Version History
        upd = await client.patch(
            f"/api/apexpilot/strategies/{strat['id']}",
            json={"config": {**strat["config"], "tp_pct": 3.5}, "change_note": "Increased TP to 3.5%"},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["version"] == 2
        assert upd.json()["dna_hash"] != strat["dna_hash"]

        vers = (await client.get(f"/api/apexpilot/strategies/{strat['id']}/versions", headers=headers)).json()
        assert len(vers) == 2

        # 7. Backtest + Out-of-Sample + Walk-Forward + Robustness Score
        bt = await client.post(
            "/api/apexpilot/backtest",
            json={"strategy_id": strat["id"], "symbols": ["BTC-USD"], "timeframe": "15m"},
            headers=headers,
        )
        assert bt.status_code == 200
        bt_data = bt.json()
        assert "robustness" in bt_data and 0 <= bt_data["robustness"]["score"] <= 100
        assert "out_of_sample" in bt_data["metrics"]
        assert "walk_forward" in bt_data["metrics"]

        # 8. Pair Compatibility Check
        compat = (await client.get("/api/apexpilot/pairs/compatibility?timeframe=15m", headers=headers)).json()
        assert len(compat) >= 30

        # 9. Approve Strategy & Enable Bot + Evaluate Live Signal + Correlation Guard
        assert (await client.post(f"/api/apexpilot/strategies/{strat['id']}/approve", json={"note": "Approved for E2E"}, headers=headers)).status_code == 200
        en = await client.post(f"/api/apexpilot/bots/{bot['id']}/action", json={"action": "enable"}, headers=headers)
        assert en.status_code == 200 and en.json()["status"] == "ACTIVE"

        async with AsyncSessionLocal() as db:
            b_obj = (await db.execute(select(TradingBot).where(TradingBot.id == bot["id"]))).scalar_one()
            sigs = await bot_runner.evaluate_bot(db, b_obj)
            await db.commit()
            assert len(sigs) >= 1

            # Re-evaluating same bar must NOT produce duplicate signals/orders
            sigs_dup = await bot_runner.evaluate_bot(db, b_obj)
            assert len(sigs_dup) == 0

        # Check signals & notifications persisted
        all_sigs = (await client.get("/api/apexpilot/signals", headers=headers)).json()
        assert len(all_sigs) >= 1
        notifs = (await client.get("/api/apexpilot/notifications", headers=headers)).json()
        assert len(notifs) >= 1

        # 10. AI Assistant inside Bot
        ask_hi = await client.post(
            f"/api/apexpilot/bots/{bot['id']}/assistant",
            json={"question": "Explain my strategy in Hindi"},
            headers=headers,
        )
        assert ask_hi.status_code == 200
        assert len(ask_hi.json()["answer"]) > 10

        ask_ov = await client.post(
            f"/api/apexpilot/bots/{bot['id']}/assistant",
            json={"question": "Is my strategy overfitted?"},
            headers=headers,
        )
        assert ask_ov.status_code == 200
        assert "Robustness Score" in ask_ov.json()["answer"]

        # 11. Pause, Resume, Duplicate, Emergency Stop All, Dashboard
        await client.post(f"/api/apexpilot/bots/{bot['id']}/action", json={"action": "pause"}, headers=headers)
        await client.post(f"/api/apexpilot/bots/{bot['id']}/action", json={"action": "resume"}, headers=headers)
        dup = await client.post(f"/api/apexpilot/bots/{bot['id']}/action", json={"action": "duplicate"}, headers=headers)
        assert dup.status_code == 200

        es = await client.post("/api/apexpilot/bots/emergency-stop-all", headers=headers)
        assert es.status_code == 200 and es.json()["stopped_count"] >= 1

        dash = (await client.get("/api/apexpilot/dashboard", headers=headers)).json()
        assert dash["active_bots"] == 0
        assert dash["total_signals"] >= 1

        # 12. User Isolation Check (via BetaInvite)
        from app.core.database import AsyncSessionLocal as _ASL
        from app.models.beta import BetaInvite as _BI
        async with _ASL() as _db:
            _db.add(_BI(code="PILOT-ISO-1", max_uses=5))
            await _db.commit()
        reg2 = await client.post(
            "/api/auth/register",
            json={"email": "iso_pilot@example.com", "username": "iso_pilot", "password": "Password123!", "invite_code": "PILOT-ISO-1"},
        )
        h2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}
        iso = await client.post(f"/api/apexpilot/bots/{bot['id']}/action", json={"action": "enable"}, headers=h2)
        assert iso.status_code == 404
