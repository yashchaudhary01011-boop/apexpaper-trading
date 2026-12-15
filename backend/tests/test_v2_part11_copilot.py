"""Part 11 Tests: AI Trading Intelligence & Copilot — Grounded Chat, History, Recommendations & Isolation."""
import json
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.account import TradingAccount
from app.models.apexpilot import BacktestRun
from app.models.user import User


@pytest.mark.asyncio
async def test_part11_copilot_chat_history_recommendations_and_isolation():
    uid_a, uid_b = str(uuid.uuid4()), str(uuid.uuid4())
    acc_a = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        for idx, uid in enumerate((uid_a, uid_b)):
            db.add(
                User(
                    id=uid,
                    email=f"p11_{idx}_{uid[:8]}@example.com",
                    username=f"p11_{idx}_{uid[:8]}",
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
                name="Part11 Copilot Acc",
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
        # 1. Create & approve strategy v1
        s_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr_a,
            json={
                "name": "Part11 Copilot Strat",
                "config": {
                    "timeframe": "15m",
                    "direction": "LONG",
                    "buy_conditions": [{"left": "close", "op": ">", "right": 0}],
                    "sell_conditions": [],
                    "sl_pct": 2.0,
                    "tp_pct": 4.0,
                },
                "auto_create_bot": False,
            },
        )
        assert s_res.status_code == 200
        sid = s_res.json()["strategy"]["id"]
        assert (await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr_a, json={"note": "v1"})).status_code == 200

        # Seed a weak BacktestRun so evidence-based recommendations trigger
        bt_id = str(uuid.uuid4())
        async with AsyncSessionLocal() as db:
            db.add(
                BacktestRun(
                    id=bt_id,
                    user_id=uid_a,
                    strategy_id=sid,
                    strategy_version=1,
                    timeframe="15m",
                    symbols_json='["BTC-USD"]',
                    params_json='{"lookback_days": 30}',
                    metrics_json=json.dumps({"total_trades": 12, "net_pnl": -1200.0, "win_rate": 25.0, "profit_factor": 0.65, "max_drawdown_pct": 14.5}),
                    robustness_json=json.dumps({"score": 35, "grade": "D", "warnings": ["High drawdown"]}),
                    equity_curve_json="[]",
                    trades_json="[]",
                    status="COMPLETED",
                    progress_pct=100,
                )
            )
            await db.commit()

        # 2. Grounded chat queries persist history & cite data_sources
        chat1 = await client.post(
            "/api/apexpilot/copilot/chat",
            headers=hdr_a,
            json={"question": "Show my portfolio risk & exposure", "account_id": acc_a},
        )
        assert chat1.status_code == 200
        assert "TradingAccount" in chat1.json()["data_sources"]
        assert "[FACT]" in chat1.json()["answer"]

        chat2 = await client.post(
            "/api/apexpilot/copilot/chat",
            headers=hdr_a,
            json={"question": "Explain latest backtest robustness", "account_id": acc_a},
        )
        assert chat2.status_code == 200
        assert "BacktestRun" in chat2.json()["data_sources"]
        assert chat2.json()["facts"]["robustness_score"] == 35

        hist = await client.get("/api/apexpilot/copilot/history", headers=hdr_a)
        assert hist.status_code == 200
        assert len(hist.json()["messages"]) == 4

        # User B history must remain isolated (empty)
        hist_b = await client.get("/api/apexpilot/copilot/history", headers=hdr_b)
        assert hist_b.status_code == 200
        assert len(hist_b.json()["messages"]) == 0

        # 3. Generate evidence-based recommendations & accept as DRAFT v2 (never auto-approved)
        gen = await client.post("/api/apexpilot/copilot/recommendations/generate", headers=hdr_a)
        assert gen.status_code == 200
        recs = gen.json()["recommendations"]
        assert len(recs) >= 1
        rec_id = recs[0]["id"]

        # User B cannot respond to User A's recommendation
        assert (
            await client.post(
                f"/api/apexpilot/copilot/recommendations/{rec_id}/respond",
                headers=hdr_b,
                json={"action": "REJECT"},
            )
        ).status_code == 404

        acc_rec = await client.post(
            f"/api/apexpilot/copilot/recommendations/{rec_id}/respond",
            headers=hdr_a,
            json={"action": "ACCEPT"},
        )
        assert acc_rec.status_code == 200
        assert acc_rec.json()["status"] == "ACCEPTED"
        assert acc_rec.json()["draft_version_created"] == 2

        # Verify Strategy v2 is DRAFT (not auto-approved)
        s_after = await client.get(f"/api/apexpilot/strategies/{sid}", headers=hdr_a)
        assert s_after.json()["version"] == 2
        assert s_after.json()["approval_status"] == "DRAFT"
