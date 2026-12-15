"""Part 12 Tests: Full Cross-Part Integration & Operational Health Verification."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.account import TradingAccount
from app.models.user import User
from app.apexpilot.dsl_v2 import DSLMetadata, StrategyDSLv2


@pytest.mark.asyncio
async def test_part12_full_platform_integration_and_health():
    uid = str(uuid.uuid4())
    acc_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                email=f"p12_{uid[:8]}@example.com",
                username=f"p12_{uid[:8]}",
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
                name="Part12 Integrated Paper",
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
        # 1. Operational /health check
        h = await client.get("/health")
        assert h.status_code == 200
        hb = h.json()
        assert hb["status"] == "ok"
        assert hb["execution_mode"] == "PAPER_TRADING_ONLY"
        assert "ws_connections" in hb

        # 2. Create Code Lab Strategy -> Validate -> Approve -> Create & Start Bot -> Risk -> Analytics -> Copilot
        dsl_payload = StrategyDSLv2(
            metadata=DSLMetadata(name="Part12 Code Bot Strat", author_mode="CODE_LAB"),
            python_code="def generate_signal(ctx):\n    return (None, 'Wait')\n",
        ).model_dump()
        s_res = await client.post("/api/apexpilot/strategies", headers=hdr, json={"name": "Part12 Code Bot Strat", "dsl": dsl_payload, "auto_create_bot": False})
        assert s_res.status_code == 200
        sid = s_res.json()["strategy"]["id"]

        assert (await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr, json={"note": "Part 12 approved"})).status_code == 200

        b_res = await client.post(
            "/api/apexpilot/bots",
            headers=hdr,
            json={
                "name": "Part12 Integrated Bot",
                "account_id": acc_id,
                "strategy_id": sid,
                "timeframe": "15m",
                "symbols": ["BTC-USD"],
                "risk_config": {"capital_allocation": 20000.0},
                "enable_immediately": True,
            },
        )
        assert b_res.status_code == 200
        bot_id = b_res.json()["id"]
        assert b_res.json()["status"] == "ACTIVE"

        # 3. Risk Dashboard + Analytics + Copilot all respond cleanly on integrated state
        assert (await client.get(f"/api/apexpilot/risk/dashboard?account_id={acc_id}", headers=hdr)).status_code == 200
        assert (await client.get(f"/api/analytics/{acc_id}/advanced", headers=hdr)).status_code == 200
        chat = await client.post("/api/apexpilot/copilot/chat", headers=hdr, json={"question": "Show my portfolio risk", "account_id": acc_id, "bot_id": bot_id})
        assert chat.status_code == 200
        assert "[FACT]" in chat.json()["answer"]
