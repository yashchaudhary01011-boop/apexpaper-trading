"""Tests for ApexPaper V2 Part 4: AI Strategy Architect, DSL v2.0, Validation & Approval Lifecycle."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from unittest.mock import AsyncMock, patch

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.apexpilot.dsl_v2 import StrategyDSLv2, compile_dsl_to_v1_config
from app.apexpilot.validator import validate_strategy_dsl
from app.apexpilot.architect_service import generate_strategy_architecture


async def _register_user(client: AsyncClient, prefix: str) -> str:
    tag = uuid.uuid4().hex[:8]
    uid = str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        u = User(
            id=uid,
            email=f"{prefix}_{tag}@example.com",
            username=f"{prefix}_{tag}",
            hashed_password=hash_password("StrongPassword123!"),
            is_active=True,
            is_admin=False,
            role="USER",
            beta_status="APPROVED",
        )
        db.add(u)
        await db.commit()
    return create_access_token(uid)


@pytest.mark.asyncio
async def test_gold_mcx_prompt_parsing_and_dsl_generation():
    prompt = (
        "Create a Gold MCX intraday strategy using EMA 20 and EMA 50, "
        "liquidity sweep, BOS confirmation, 15-minute entry timeframe, SL 1.5%, 1% risk and 1:2.5 risk-reward."
    )
    res = await generate_strategy_architecture(prompt)
    assert res["status"] == "VALID"
    assert res["provider"] == "deterministic_local"
    dsl = res["dsl"]
    assert dsl["dsl_version"] == "2.0"
    assert "GOLD-MCX" in dsl["market_scope"]["instruments"]
    assert dsl["market_scope"]["entry_timeframe"] == "15m"
    assert dsl["position_sizing"]["risk_per_trade_pct"] == 1.0
    assert dsl["exit"]["take_profit"]["type"] == "RR_MULTIPLE"
    assert dsl["exit"]["take_profit"]["value"] == 2.5
    assert res["compiled_config"]["tp_pct"] == pytest.approx(3.75, rel=1e-3)


@pytest.mark.asyncio
async def test_missing_parameter_and_unsupported_feature_detection():
    vague = await generate_strategy_architecture("Buy when price goes up")
    assert vague["status"] == "NEEDS_INPUT"
    assert "entry_conditions" in vague["missing_fields"]

    unsupported = await generate_strategy_architecture("Trade BTC-USD using Ichimoku cloud and Elliott wave on 15m")
    assert unsupported["status"] == "UNSUPPORTED_FEATURE"
    assert unsupported["validation"]["is_valid"] is False
    codes = [e["code"] for e in unsupported["validation"]["errors"]]
    assert "UNSUPPORTED_FEATURE" in codes


def test_deterministic_validator_blocks_invalid_risk_and_live_mode():
    dsl = StrategyDSLv2.model_validate(
        {
            "dsl_version": "2.0",
            "metadata": {"name": "Unsafe Risk Strategy"},
            "market_scope": {"instruments": ["BTC-USD"], "entry_timeframe": "15m"},
            "entry": {
                "direction": "LONG",
                "long_conditions": [{"left": "ema_fast", "op": "crosses_above", "right": "ema_slow"}],
            },
            "exit": {"stop_loss": {"type": "PERCENT", "value": 50.0}},
            "position_sizing": {"risk_per_trade_pct": 20.0},
        }
    )
    val = validate_strategy_dsl(dsl)
    assert val.is_valid is False
    assert val.status == "INVALID"
    codes = {e.code for e in val.errors}
    assert "INVALID_STOP_LOSS" in codes
    assert "RISK_LIMIT_EXCEEDED" in codes


@pytest.mark.asyncio
async def test_ai_provider_failure_and_malformed_response_never_fabricated():
    with patch("app.apexpilot.architect_service.get_settings") as mock_settings:
        mock_settings.return_value.GEMINI_API_KEY = "fake-test-key"
        mock_settings.return_value.GEMINI_MODEL = "gemini-2.0-flash"
        mock_settings.return_value.AI_TIMEOUT_SECONDS = 2.0
        mock_settings.return_value.AI_MAX_TOKENS = 500

        with patch(
            "app.apexpilot.architect_service._call_gemini_dsl",
            new=AsyncMock(side_effect=RuntimeError("AI provider timeout")),
        ):
            res = await generate_strategy_architecture("Buy BTC on EMA 9/21 crossover 15m")
            assert res["status"] == "PROVIDER_ERROR"
            assert res["dsl"] is None
            assert "timeout" in res["error"].lower()

        with patch(
            "app.apexpilot.architect_service._call_gemini_dsl",
            new=AsyncMock(return_value={"bad": "schema"}),
        ):
            res2 = await generate_strategy_architecture("Buy BTC on EMA 9/21 crossover 15m")
            assert res2["status"] == "PROVIDER_ERROR"
            assert res2["dsl"] is None


@pytest.mark.asyncio
async def test_strategy_api_lifecycle_versioning_ownership_and_approval():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tok_a = await _register_user(client, "strat_a")
        tok_b = await _register_user(client, "strat_b")
        hdr_a = {"Authorization": f"Bearer {tok_a}"}
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        # 1. Architect endpoint
        arch = await client.post(
            "/api/apexpilot/ai/architect",
            headers=hdr_a,
            json={"prompt": "Buy BTC-USD when EMA 9 crosses above EMA 21 on 15m, SL 1.5%, TP 3%"},
        )
        assert arch.status_code == 200, arch.text
        body = arch.json()
        assert body["validation"]["is_valid"] is True

        # 2. Save Draft
        created = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr_a,
            json={
                "name": "BTC EMA V2 Test",
                "dsl": body["dsl"],
                "auto_create_bot": False,
            },
        )
        assert created.status_code == 200, created.text
        strat = created.json()["strategy"]
        sid = strat["id"]
        assert strat["version"] == 1
        assert strat["approval_status"] == "VALIDATED"

        # 3. Ownership check: User B cannot read or approve User A's strategy
        r_b = await client.get(f"/api/apexpilot/strategies/{sid}", headers=hdr_b)
        assert r_b.status_code == 404
        a_b = await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr_b, json={})
        assert a_b.status_code == 404

        # 4. Approve v1
        app_res = await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr_a, json={})
        assert app_res.status_code == 200, app_res.text
        assert app_res.json()["strategy"]["approval_status"] == "APPROVED"
        assert app_res.json()["ready_for_backtest"] is True

        # 5. Modifying an approved strategy creates v2 and resets approval_status
        upd_dsl = dict(body["dsl"])
        upd_dsl["exit"]["stop_loss"]["value"] = 2.0
        upd = await client.patch(
            f"/api/apexpilot/strategies/{sid}",
            headers=hdr_a,
            json={"dsl": upd_dsl, "change_note": "Widened SL to 2%"},
        )
        assert upd.status_code == 200, upd.text
        assert upd.json()["version"] == 2
        assert upd.json()["approval_status"] == "VALIDATED"

        # 6. Version history contains v2 and v1
        vers = await client.get(f"/api/apexpilot/strategies/{sid}/versions", headers=hdr_a)
        assert vers.status_code == 200
        assert [v["version"] for v in vers.json()] == [2, 1]
