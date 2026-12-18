import os
import sys
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_part3_security.db"
os.environ["ENABLE_SIMULATED_FALLBACK"] = "true"

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, Base, engine
from app.main import app
from app.models.user import User
from app.services.ws_broadcaster import WebSocketBroadcaster


class _FakeWS:
    def __init__(self):
        self.accepted = 0
        self.closed = False
        self.close_code = None

    async def accept(self):
        self.accepted += 1

    async def close(self, code=1000, reason=""):
        self.closed = True
        self.close_code = code


@pytest.mark.asyncio
async def test_part3_end_to_end_security_validation(monkeypatch):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    from app.core.monitoring import get_or_create_beta_access
    async with AsyncSessionLocal() as db:
        cfg = await get_or_create_beta_access(db)
        cfg.invite_only_enabled = False
        await db.commit()

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Register User A and User B
            r_a = await client.post(
                "/api/auth/register",
                json={"email": "usera@example.com", "username": "user_a_sec", "password": "Password123!"},
            )
            assert r_a.status_code == 200
            tok_a = r_a.json()["access_token"]

            r_b = await client.post(
                "/api/auth/register",
                json={"email": "userb@example.com", "username": "user_b_sec", "password": "Password123!"},
            )
            assert r_b.status_code == 200
            tok_b = r_b.json()["access_token"]

            # 2. Cross-tenant BOLA: User B cannot bind a strategy/bot to User A's account_id
            acc_a = (await client.get("/api/accounts", headers={"Authorization": f"Bearer {tok_a}"})).json()
            acc_a_id = acc_a[0]["id"]

            bola_res = await client.post(
                "/api/apexpilot/strategies",
                headers={"Authorization": f"Bearer {tok_b}"},
                json={
                    "name": "BOLA Attempt",
                    "description": "Cross tenant",
                    "auto_create_bot": True,
                    "account_id": acc_a_id,
                    "config": {"timeframe": "15m", "risk_per_trade_pct": 1.0},
                },
            )
            assert bola_res.status_code == 404

            # 3. Ordinary user cannot access /api/founder/overview (403)
            founder_res = await client.get("/api/founder/overview", headers={"Authorization": f"Bearer {tok_b}"})
            assert founder_res.status_code == 403

            # 4. Founder email cannot escalate if an ADMIN already exists
            async with AsyncSessionLocal() as db:
                ua = (await db.execute(select(User).where(User.username == "user_a_sec"))).scalar_one()
                ua.is_admin = True
                ua.role = "ADMIN"
                await db.commit()

            get_settings.cache_clear()
            monkeypatch.setenv("FOUNDER_EMAIL", "late_claim@example.com")
            r_c = await client.post(
                "/api/auth/register",
                json={"email": "late_claim@example.com", "username": "user_c_sec", "password": "Password123!"},
            )
            assert r_c.status_code == 200
            assert r_c.json()["user"]["is_admin"] is False
            assert r_c.json()["user"]["role"] == "USER"
            get_settings.cache_clear()

            # 5. Cookie + Double-Submit CSRF + Logout token_version revocation
            login_res = await client.post(
                "/api/auth/login",
                json={"username_or_email": "user_b_sec", "password": "Password123!"},
            )
            assert login_res.status_code == 200
            assert "apexpaper_session" in login_res.cookies
            assert "apexpaper_csrf" in login_res.cookies
            csrf_val = login_res.cookies["apexpaper_csrf"]

            # Cookie-only POST without X-CSRF-Token must fail with 403
            client.cookies.update(login_res.cookies)
            no_csrf = await client.post("/api/auth/logout")
            assert no_csrf.status_code == 403

            # Logout with X-CSRF-Token succeeds and revokes prior Bearer JWT
            ok_logout = await client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_val})
            assert ok_logout.status_code == 200

            revoked_me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok_b}"})
            assert revoked_me.status_code == 401

            # 6. Halted account cannot place orders (seed fresh tick so halt check is exercised)
            from datetime import datetime, timezone
            from app.market_data.base import NormalizedTick
            from app.market_data.manager import market_data_manager

            now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
            market_data_manager.latest_ticks["BTC-USD"] = NormalizedTick(
                symbol="BTC-USD",
                provider="test_feed",
                price=95000.0,
                bid=94995.0,
                ask=95005.0,
                volume_24h=1_000_000.0,
                change_24h_pct=1.0,
                timestamp_ms=now_ms,
                is_live=True,
            )
            client.cookies.clear()
            async with AsyncSessionLocal() as db:
                from app.models.account import TradingAccount
                acc_obj = (await db.execute(select(TradingAccount).where(TradingAccount.id == acc_a_id))).scalar_one()
                acc_obj.is_trading_halted = True
                acc_obj.halt_reason = "Security test halt"
                await db.commit()

            halted_ord = await client.post(
                "/api/orders",
                headers={"Authorization": f"Bearer {tok_a}"},
                json={"account_id": acc_a_id, "symbol": "BTC-USD", "side": "BUY", "order_type": "MARKET", "quantity": 0.01},
            )
            assert halted_ord.status_code in (400, 403)
    finally:
        await engine.dispose()
        if os.path.exists("test_part3_security.db"):
            os.remove("test_part3_security.db")


@pytest.mark.asyncio
async def test_ws_broadcaster_update_auth_and_disconnect_user():
    b = WebSocketBroadcaster()
    ws = _FakeWS()
    await b.connect(ws, user_id=None, is_admin=False)
    assert ws.accepted == 1

    # Upgrade auth in place MUST NOT call ws.accept() a second time
    await b.update_auth(ws, user_id="u-99", is_admin=True)
    assert ws.accepted == 1
    assert b.stats()["authenticated_users"] == 1
    assert b.stats()["admin_connections"] == 1

    # Logout/suspension disconnect_user closes socket immediately
    await b.disconnect_user("u-99")
    assert ws.closed is True
    assert ws.close_code == 4001
    assert b.stats()["total_connections"] == 0
