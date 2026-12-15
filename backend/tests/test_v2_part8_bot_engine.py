"""Part 8 Tests: ApexPilot Bot Engine — Approved Immutable Versions, Capital Allocation, Activity & Isolation."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.account import TradingAccount
from app.models.user import User


@pytest.mark.asyncio
async def test_part8_approved_immutable_strategy_capital_and_activity():
    uid_a, uid_b = str(uuid.uuid4()), str(uuid.uuid4())
    acc_a = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        for idx, uid in enumerate((uid_a, uid_b)):
            db.add(
                User(
                    id=uid,
                    email=f"p8_{idx}_{uid[:8]}@example.com",
                    username=f"p8_{idx}_{uid[:8]}",
                    hashed_password=hash_password("StrongPass123!"),
                    is_active=True,
                    is_admin=False,
                    role="USER",
                    beta_status="APPROVED",
                )
            )
        db.add(
            TradingAccount(
                id=acc_a,
                user_id=uid_a,
                name="Part8 Paper Acc",
                initial_balance=100000.0,
                balance=100000.0,
                peak_equity=100000.0,
                daily_start_equity=100000.0,
            )
        )
        await db.commit()

    hdr_a = {"Authorization": f"Bearer {create_access_token(uid_a)}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token(uid_b)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create unapproved DRAFT strategy
        s_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr_a,
            json={
                "name": "Part8 Immutable Strat",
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

        # 2. Starting immediately with an unapproved strategy MUST fail (400)
        fail_bot = await client.post(
            "/api/apexpilot/bots",
            headers=hdr_a,
            json={
                "name": "Unapproved Immediate Bot",
                "account_id": acc_a,
                "strategy_id": sid,
                "timeframe": "15m",
                "symbols": ["BTC-USD"],
                "enable_immediately": True,
            },
        )
        assert fail_bot.status_code == 400

        # 3. Create PAUSED bot, verify enable fails until approved
        b_res = await client.post(
            "/api/apexpilot/bots",
            headers=hdr_a,
            json={
                "name": "Part8 Managed Bot",
                "account_id": acc_a,
                "strategy_id": sid,
                "timeframe": "15m",
                "symbols": ["BTC-USD"],
                "risk_config": {"capital_allocation": 15000.0, "risk_per_trade_pct": 1.0},
                "enable_immediately": False,
            },
        )
        assert b_res.status_code == 200
        bot_id = b_res.json()["id"]
        assert b_res.json()["risk_config"]["capital_allocation"] == 15000.0

        en_fail = await client.post(f"/api/apexpilot/bots/{bot_id}/action", headers=hdr_a, json={"action": "enable"})
        assert en_fail.status_code == 400

        # 4. Approve v1, then edit strategy to create unapproved DRAFT v2
        assert (await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr_a, json={"note": "v1 ok"})).status_code == 200
        upd = await client.patch(
            f"/api/apexpilot/strategies/{sid}",
            headers=hdr_a,
            json={"config": {"timeframe": "1h", "direction": "LONG", "buy_conditions": [{"left": "close", "op": ">", "right": 0}], "sell_conditions": [], "sl_pct": 2.0, "tp_pct": 4.0}},
        )
        assert upd.status_code == 200
        assert upd.json()["version"] == 2
        assert upd.json()["approval_status"] != "APPROVED"

        # 5. Enabling bot locks onto immutable approved v1 (NOT draft v2)
        en_ok = await client.post(f"/api/apexpilot/bots/{bot_id}/action", headers=hdr_a, json={"action": "enable"})
        assert en_ok.status_code == 200, en_ok.text
        assert en_ok.json()["status"] == "ACTIVE"
        assert en_ok.json()["strategy_version"] == 1

        # 6. Activity endpoint & user isolation
        act_a = await client.get(f"/api/apexpilot/bots/{bot_id}/activity", headers=hdr_a)
        assert act_a.status_code == 200
        assert "signals" in act_a.json()
        assert "trades" in act_a.json()
        assert "notifications" in act_a.json()

        act_b = await client.get(f"/api/apexpilot/bots/{bot_id}/activity", headers=hdr_b)
        assert act_b.status_code == 404
