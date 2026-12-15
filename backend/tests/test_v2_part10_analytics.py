"""Part 10 Tests: Advanced Analytics & Performance Intelligence."""
import uuid
from datetime import datetime, timedelta, timezone
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.account import TradingAccount
from app.models.trade import Trade
from app.models.user import User


@pytest.mark.asyncio
async def test_part10_advanced_analytics_filters_csv_and_isolation():
    uid_a, uid_b = str(uuid.uuid4()), str(uuid.uuid4())
    acc_a = str(uuid.uuid4())
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    async with AsyncSessionLocal() as db:
        for idx, uid in enumerate((uid_a, uid_b)):
            db.add(
                User(
                    id=uid,
                    email=f"p10_{idx}_{uid[:8]}@example.com",
                    username=f"p10_{idx}_{uid[:8]}",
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
                name="Part10 Analytics Acc",
                initial_balance=100000.0,
                balance=100500.0,
                peak_equity=100500.0,
                daily_start_equity=100000.0,
            )
        )
        pnls = [200.0, -80.0, 350.0, -50.0, 180.0, -100.0]
        for i, p in enumerate(pnls):
            db.add(
                Trade(
                    account_id=acc_a,
                    symbol="BTC-USD" if i < 4 else "ETH-USD",
                    asset_class="crypto",
                    side="LONG" if i % 2 == 0 else "SHORT",
                    quantity=0.1,
                    entry_price=50000.0,
                    exit_price=51000.0,
                    gross_pnl=p + 5.0,
                    fees=5.0,
                    net_pnl=p,
                    r_multiple=round(p / 100.0, 2),
                    strategy_tag="EMA Cross" if i < 4 else "RSI Reversion",
                    opened_at=t0 + timedelta(hours=i * 2),
                    closed_at=t0 + timedelta(hours=i * 2 + 1),
                )
            )
        await db.commit()

    hdr_a = {"Authorization": f"Bearer {create_access_token(uid_a)}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token(uid_b)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get(f"/api/analytics/{acc_a}/advanced", headers=hdr_a)
        assert res.status_code == 200, res.text
        d = res.json()
        assert d["summary"]["total_trades"] == 6
        assert d["net_pnl_total"] == pytest.approx(500.0)
        assert d["total_fees"] == pytest.approx(30.0)
        assert d["sharpe_ratio"] is not None
        assert d["avg_holding_minutes"] == pytest.approx(60.0)
        assert len(d["strategy_ranking"]) == 2
        assert len(d["daily_pnl"]) >= 1
        assert d["insights"][0]["type"] == "SAMPLE_SIZE"  # 6 < 10 guard

        # Symbol filter
        btc = await client.get(f"/api/analytics/{acc_a}/advanced?symbol=BTC-USD", headers=hdr_a)
        assert btc.status_code == 200
        assert btc.json()["summary"]["total_trades"] == 4
        assert btc.json()["sharpe_ratio"] is None  # 4 < 5 guard

        # CSV export
        csv_res = await client.get(f"/api/analytics/{acc_a}/export-csv", headers=hdr_a)
        assert csv_res.status_code == 200
        assert "trade_id,symbol,side" in csv_res.text

        # User B isolation
        assert (await client.get(f"/api/analytics/{acc_a}/advanced", headers=hdr_b)).status_code == 404
        assert (await client.get(f"/api/analytics/{acc_a}/export-csv", headers=hdr_b)).status_code == 404
