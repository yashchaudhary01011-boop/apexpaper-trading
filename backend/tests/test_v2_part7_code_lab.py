"""Part 7 Tests: Code Lab AST Security, Isolated Subprocess Sandbox, DSL/Backtest Integration & API."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.apexpilot.code_sandbox import (
    evaluate_python_series_in_sandbox,
    validate_python_strategy_ast,
)
from app.apexpilot.dsl_v2 import DSLMetadata, StrategyDSLv2, compile_dsl_to_v1_config
from app.apexpilot.validator import validate_strategy_dsl
from app.apexpilot.rule_engine import evaluate_strategy_on_candles
from app.apexpilot.backtester import _simulate_candles_slice
from app.market_data.base import NormalizedCandle


def _candles(n: int = 80) -> list[NormalizedCandle]:
    t0 = 1_700_000_000
    out = []
    for i in range(n):
        p = 100.0 + i * 0.5
        out.append(
            NormalizedCandle(
                symbol="BTC-USD",
                timeframe="15m",
                time=t0 + i * 900,
                open=p - 0.2,
                high=p + 0.6,
                low=p - 0.6,
                close=p,
                volume=1000.0 + i * 10,
            )
        )
    return out


def test_sandbox_ast_blocks_imports_dunders_and_builtins():
    for bad_code, expected_code in [
        ("import os\ndef generate_signal(ctx): return None, 'x'", "FORBIDDEN_IMPORT"),
        ("from sys import exit\ndef generate_signal(ctx): return None, 'x'", "FORBIDDEN_IMPORT"),
        ("def generate_signal(ctx): return ().__class__, 'x'", "FORBIDDEN_DUNDER"),
        ("def generate_signal(ctx): return eval('1+1'), 'x'", "FORBIDDEN_BUILTIN"),
        ("def generate_signal(ctx): return open('/etc/passwd'), 'x'", "FORBIDDEN_BUILTIN"),
        ("def other_fn(ctx): return 'BUY', 'x'", "MISSING_ENTRYPOINT"),
        ("def generate_signal(ctx)\n    return None", "SYNTAX_ERROR"),
    ]:
        res = validate_python_strategy_ast(bad_code)
        assert res["valid"] is False
        assert any(e["code"] == expected_code for e in res["errors"]), res


def test_sandbox_execution_dsl_validator_and_backtest_parity():
    code = '''def generate_signal(ctx):
    if ctx["close"] > 120:
        print("Triggered BUY at", ctx["close"])
        return "BUY", "Above 120"
    return None, "Waiting"
'''
    dsl = StrategyDSLv2(
        metadata=DSLMetadata(name="Py Code Strategy", author_mode="CODE_LAB"),
        python_code=code,
    )
    v_res = validate_strategy_dsl(dsl)
    assert v_res.is_valid is True, v_res.errors

    compiled = compile_dsl_to_v1_config(dsl)
    assert compiled["python_code"] == code

    bars = _candles(80)
    # Single-bar rule_engine parity
    sig, sat, snap, reason = evaluate_strategy_on_candles(compiled, bars)
    assert sig == "BUY"
    assert "Above 120" in reason

    # Series sandbox + print logs
    series = evaluate_python_series_in_sandbox(code, bars, {}, [30, 50, 79])
    assert series["ok"] is True
    assert len(series["logs"]) >= 1

    # Backtester simulation
    bt = _simulate_candles_slice(
        config=compiled,
        symbol="BTC-USD",
        candles=bars,
        initial_capital=100000.0,
        risk_per_trade_pct=1.0,
        leverage=1.0,
        spread_bps=2.0,
        commission_bps=5.0,
        slippage_bps=1.5,
    )
    assert len(bt["trades"]) >= 1


@pytest.mark.asyncio
async def test_code_lab_api_templates_test_save_version_and_isolation():
    uid_a, uid_b = str(uuid.uuid4()), str(uuid.uuid4())
    async with AsyncSessionLocal() as db:
        for idx, uid in enumerate((uid_a, uid_b)):
            db.add(
                User(
                    id=uid,
                    email=f"codelab_{idx}_{uid[:8]}@example.com",
                    username=f"codelab_{idx}_{uid[:8]}",
                    hashed_password=hash_password("StrongPass123!"),
                    is_active=True,
                    is_admin=False,
                    role="USER",
                    beta_status="APPROVED",
                )
            )
        await db.commit()
    hdr_a = {"Authorization": f"Bearer {create_access_token(uid_a)}"}
    hdr_b = {"Authorization": f"Bearer {create_access_token(uid_b)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        tpl_res = await client.get("/api/apexpilot/code-lab/templates", headers=hdr_a)
        assert tpl_res.status_code == 200
        assert len(tpl_res.json()["templates"]) >= 3

        # Malicious import must be rejected cleanly
        bad_test = await client.post(
            "/api/apexpilot/code-lab/test",
            headers=hdr_a,
            json={"code": "import os\ndef generate_signal(ctx): return None, 'x'", "symbol": "BTC-USD", "timeframe": "15m"},
        )
        assert bad_test.status_code == 200
        assert bad_test.json()["valid"] is False
        assert bad_test.json()["errors"][0]["code"] == "FORBIDDEN_IMPORT"

        # Valid code saves via StrategyDSLv2, versions, approves, and enforces ownership
        code = "def generate_signal(ctx):\n    return ('BUY', 'Test') if ctx['close'] > 0 else (None, 'Wait')\n"
        dsl_payload = StrategyDSLv2(
            metadata=DSLMetadata(name="My Code Strat", author_mode="CODE_LAB"),
            python_code=code,
        ).model_dump()

        create_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr_a,
            json={"name": "My Code Strat", "dsl": dsl_payload, "auto_create_bot": False},
        )
        assert create_res.status_code == 200, create_res.text
        sid = create_res.json()["strategy"]["id"]
        assert create_res.json()["strategy"]["version"] == 1

        # User B cannot access User A's Code Lab strategy
        assert (await client.get(f"/api/apexpilot/strategies/{sid}", headers=hdr_b)).status_code == 404

        # Approve v1
        app_res = await client.post(f"/api/apexpilot/strategies/{sid}/approve", headers=hdr_a, json={"note": "Code Lab approved"})
        assert app_res.status_code == 200
        assert app_res.json()["strategy"]["approval_status"] == "APPROVED"
