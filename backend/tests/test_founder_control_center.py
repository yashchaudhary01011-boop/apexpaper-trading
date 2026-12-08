from datetime import datetime, timedelta, timezone
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.beta import BetaInvite, UserSession
from app.models.user import User


@pytest.mark.asyncio
async def test_founder_rbac_live_monitor_audit_and_persistence():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Verify demo_trader is strictly USER and blocked from Founder Control Center
        demo_res = await client.post("/api/auth/demo")
        assert demo_res.status_code == 200
        assert demo_res.json()["user"]["role"] == "USER"
        assert demo_res.json()["user"]["is_admin"] is False
        demo_hdr = {"Authorization": f"Bearer {demo_res.json()['access_token']}"}
        assert (await client.get("/api/founder/overview", headers=demo_hdr)).status_code == 403

        # Seed explicit Founder ADMIN account + closed-beta invite
        async with AsyncSessionLocal() as db:
            adm = (await db.execute(select(User).where(User.email == "founder_cc@apexpaper.local"))).scalar_one_or_none()
            if not adm:
                adm = User(
                    email="founder_cc@apexpaper.local",
                    username="founder_cc",
                    hashed_password=hash_password("FounderPass123!"),
                    is_admin=True,
                    role="ADMIN",
                    beta_status="APPROVED",
                )
                db.add(adm)
            db.add(BetaInvite(code="FCC-TEST-1", max_uses=5))
            await db.commit()
            await db.refresh(adm)
            admin_tok = create_access_token(adm.id)
        admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

        # 2. Register a normal USER with invite code
        reg = await client.post(
            "/api/auth/register",
            json={"email": "founder_test_u1@test.com", "username": "founder_u1", "password": "Password123!", "invite_code": "FCC-TEST-1"},
        )
        if reg.status_code == 400:
            reg = await client.post(
                "/api/auth/login",
                json={"username_or_email": "founder_u1", "password": "Password123!"},
            )
        assert reg.status_code == 200
        u1 = reg.json()["user"]
        u1_id = u1["id"]
        assert u1["role"] == "USER"
        assert u1["is_admin"] is False
        u1_hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 3. Normal USER must be blocked from ALL Founder Control Center APIs (403)
        for ep in [
            "/api/founder/overview",
            "/api/founder/users/live",
            "/api/founder/timeline",
            f"/api/founder/users/{u1_id}",
            "/api/founder/system-health",
            "/api/founder/audit-logs",
        ]:
            assert (await client.get(ep, headers=u1_hdr)).status_code == 403
        assert (
            await client.post(f"/api/founder/users/{u1_id}/status", json={"action": "suspend"}, headers=u1_hdr)
        ).status_code == 403

        # 4. Activity event with object_id + Session heartbeat -> Online status
        ev = await client.post(
            "/api/beta/events",
            json={"event_name": "first_market_opened", "object_id": "BTC-USD", "properties": {"symbol": "BTC-USD"}},
            headers=u1_hdr,
        )
        assert ev.status_code == 200

        hb = await client.post(
            "/api/beta/session/heartbeat",
            json={"session_key": f"sess-test-{u1_id[:8]}", "current_page": "terminal/trade", "last_action": "opened_chart", "device": "1440x900"},
            headers=u1_hdr,
        )
        assert hb.status_code == 200

        live = (await client.get("/api/founder/users/live", headers=admin_hdr)).json()
        u1_row = next(r for r in live if r["user_id"] == u1_id)
        assert u1_row["online"] is True
        assert u1_row["current_page"] == "terminal/trade"

        # 5. Simulate stale heartbeat (>120s ago) -> User must show OFFLINE
        async with AsyncSessionLocal() as db:
            sess = (await db.execute(select(UserSession).where(UserSession.user_id == u1_id))).scalars().first()
            sess.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=180)
            await db.commit()

        live_after = (await client.get("/api/founder/users/live", headers=admin_hdr)).json()
        u1_row_after = next(r for r in live_after if r["user_id"] == u1_id)
        assert u1_row_after["online"] is False

        # 6. Admin Overview, Timeline, System Health & Individual User Details
        ov = (await client.get("/api/founder/overview", headers=admin_hdr)).json()
        assert ov["total_registered_users"] >= 2
        assert "mau" in ov and "total_paper_trades" in ov

        tl = (await client.get(f"/api/founder/timeline?user_id={u1_id}", headers=admin_hdr)).json()
        assert any(t["event_name"] == "first_market_opened" and t["object_id"] == "BTC-USD" for t in tl)

        sh = (await client.get("/api/founder/system-health", headers=admin_hdr)).json()
        assert sh["database_connected"] is True

        detail = (await client.get(f"/api/founder/users/{u1_id}", headers=admin_hdr)).json()
        assert detail["data_classification"] == "PAPER_TRADING_SIMULATED_ONLY"
        assert detail["profile"]["id"] == u1_id

        # 7. Suspend user -> blocked (403); Reactivate -> allowed (200); Audit logs recorded
        susp = await client.post(
            f"/api/founder/users/{u1_id}/status",
            json={"action": "suspend", "reason": "Test suspension"},
            headers=admin_hdr,
        )
        assert susp.status_code == 200 and susp.json()["beta_status"] == "SUSPENDED"
        assert (await client.get("/api/accounts", headers=u1_hdr)).status_code == 403

        react = await client.post(
            f"/api/founder/users/{u1_id}/status",
            json={"action": "reactivate", "reason": "Test reactivation"},
            headers=admin_hdr,
        )
        assert react.status_code == 200 and react.json()["beta_status"] == "APPROVED"
        assert (await client.get("/api/accounts", headers=u1_hdr)).status_code == 200

        audits = (await client.get("/api/founder/audit-logs", headers=admin_hdr)).json()
        actions = [a["action"] for a in audits]
        assert "view_user_detail" in actions
        assert "user_suspend" in actions
        assert "user_reactivate" in actions
