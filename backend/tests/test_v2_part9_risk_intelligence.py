"""Part 9 Tests: Advanced Risk & Portfolio Intelligence — Dynamic Sizing, Exposure, Kill Switch & Persistence."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.engine.risk import compute_dynamic_position_size
from app.models.account import TradingAccount
from app.models.position import Position
from app.models.user import User


def test_dynamic_position_sizing_volatility_scaling():
    # Low volatility (ATR 1% of price): full 1.0x risk
    normal = compute_dynamic_position_size(
        equity=100000.0,
        buying_power=100000.0,
        risk_pct=1.0,
        entry_price=50000.0,
        stop_loss_price=49000.0,
        atr_value=500.0,
    )
    assert normal["volatility_scale"] == 1.0
    assert normal["qty"] == pytest.approx(1.0)

    # High volatility (ATR 6% of price): scaled down by 3/6 = 0.5x
    high_vol = compute_dynamic_position_size(
        equity=100000.0,
        buying_power=100000.0,
        risk_pct=1.0,
        entry_price=50000.0,
        stop_loss_price=49000.0,
        atr_value=3000.0,
    )
    assert high_vol["volatility_scale"] == pytest.approx(0.5)
    assert high_vol["qty"] == pytest.approx(0.5)


@pytest.mark.asyncio
async def test_part9_risk_dashboard_kill_switch_resume_and_isolation():
    uid_a, uid_b = str(uuid.uuid4()), str(uuid.uuid4())
    acc_a = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        for idx, uid in enumerate((uid_a, uid_b)):
            db.add(
                User(
                    id=uid,
                    email=f"p9_{idx}_{uid[:8]}@example.com",
                    username=f"p9_{idx}_{uid[:8]}",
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
                name="Part9 Portfolio",
                initial_balance=100000.0,
                balance=100000.0,
                peak_equity=100000.0,
                daily_start_equity=100000.0,
            )
        )
        db.add(
            Position(
                account_id=acc_a,
                symbol="BTC-USD",
                asset_class="crypto",
                side="LONG",
                quantity=0.5,
                avg_entry_price=50000.0,
                leverage=1.0,
                margin_used=25000.0,
            )
        )
        await db.commit()

    hdr_a = {"Authorization": f"Bearer {create_access_token(uid_a)}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token(uid_b)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # User A dashboard shows exposure, correlation group & risk score
        dash = await client.get(f"/api/apexpilot/risk/dashboard?account_id={acc_a}", headers=hdr_a)
        assert dash.status_code == 200, dash.text
        d = dash.json()
        assert d["total_exposure_usd"] > 0
        assert len(d["correlation_groups"]) >= 1
        assert d["correlation_groups"][0]["group"] == "CRYPTO_MAJORS"

        # User B isolation check
        assert (await client.get(f"/api/apexpilot/risk/dashboard?account_id={acc_a}", headers=hdr_b)).status_code == 404

        # Trigger Portfolio Kill Switch -> persists CRITICAL RiskEvent & halts account
        ks = await client.post(f"/api/apexpilot/risk/kill-switch?account_id={acc_a}", headers=hdr_a)
        assert ks.status_code == 200
        assert ks.json()["accounts_halted"] == 1

        dash2 = await client.get(f"/api/apexpilot/risk/dashboard?account_id={acc_a}", headers=hdr_a)
        assert dash2.json()["is_trading_halted"] is True
        assert any(ev["event_type"] == "PORTFOLIO_KILL_SWITCH" for ev in dash2.json()["risk_events"])

        # Resume account cleanly since drawdown is not breached
        res = await client.post(f"/api/apexpilot/risk/resume-account?account_id={acc_a}", headers=hdr_a)
        assert res.status_code == 200
        assert res.json()["status"] == "active"
