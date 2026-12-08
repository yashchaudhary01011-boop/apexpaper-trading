import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_closed_beta_access_analytics_feedback_and_admin():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Demo user is admin
        admin_tok = (await client.post("/api/auth/demo")).json()["access_token"]
        admin_hdr = {"Authorization": f"Bearer {admin_tok}"}

        # 1. Enable invite-only mode and generate an invite
        upd = await client.patch(
            "/api/beta/admin/access",
            json={"invite_only_enabled": True, "max_beta_users": 50},
            headers=admin_hdr,
        )
        assert upd.status_code == 200
        assert upd.json()["invite_only_enabled"] is True

        inv = (
            await client.post(
                "/api/beta/admin/invites",
                json={"max_uses": 1},
                headers=admin_hdr,
            )
        ).json()
        code = inv["code"]

        # 2. Uninvited signup must be blocked (403)
        blocked = await client.post(
            "/api/auth/register",
            json={"email": "noinv@test.com", "username": "noinv_user", "password": "Password123!"},
        )
        assert blocked.status_code == 403

        # 3. Invited signup succeeds (200)
        ok_reg = await client.post(
            "/api/auth/register",
            json={
                "email": "beta1@test.com",
                "username": "beta_trader_1",
                "password": "Password123!",
                "invite_code": code,
            },
        )
        if ok_reg.status_code == 400:
            ok_reg = await client.post(
                "/api/auth/login",
                json={"username_or_email": "beta_trader_1", "password": "Password123!"},
            )
        assert ok_reg.status_code == 200
        user_tok = ok_reg.json()["access_token"]
        user_hdr = {"Authorization": f"Bearer {user_tok}"}

        # 4. Non-admin cannot access admin beta dashboard or invites
        assert (await client.get("/api/beta/admin/dashboard", headers=user_hdr)).status_code == 403
        assert (await client.get("/api/beta/admin/access", headers=user_hdr)).status_code == 403

        # 5. Track product events and submit feedback with secret sanitization
        ev1 = await client.post(
            "/api/beta/events",
            json={"event_name": "first_paper_trade_placed", "properties": {"symbol": "BTC-USD"}},
            headers=user_hdr,
        )
        assert ev1.status_code == 200

        fb = await client.post(
            "/api/beta/feedback",
            json={
                "category": "bug",
                "rating": 4,
                "message": "Chart looks great password=MySecret123!",
                "page": "terminal/trade",
                "device": "390x844",
            },
            headers=user_hdr,
        )
        assert fb.status_code == 200

        # 6. Admin dashboard aggregates users, conversion, reliability & sanitized feedback
        dash = (await client.get("/api/beta/admin/dashboard", headers=admin_hdr)).json()
        assert dash["total_registered_users"] >= 2
        assert dash["first_trade_conversion_pct"] > 0
        assert "reliability" in dash
        assert any("[REDACTED]" in f["message"] for f in dash["recent_feedback"])

        # Restore invite-only to False so other tests can register freely
        await client.patch(
            "/api/beta/admin/access",
            json={"invite_only_enabled": False},
            headers=admin_hdr,
        )
