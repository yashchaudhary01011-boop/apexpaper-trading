"""Part 5 Tests: Visual Strategy Graph Compiler, SMA/Volume Indicators, Unsupported Rejection & Persistence."""
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.apexpilot.graph_compiler import VisualGraph, compile_graph_to_dsl
from app.apexpilot.dsl_v2 import compile_dsl_to_v1_config
from app.apexpilot.rule_engine import evaluate_strategy_on_candles
from app.market_data.base import NormalizedCandle


def _nested_or_graph() -> dict:
    return {
        "name": "Visual Nested OR Graph",
        "description": "(EMA20 x> EMA50 AND RSI > 55) OR (MACD x> signal AND Close > VWAP)",
        "nodes": [
            {"id": "inst", "type": "instrument", "label": "BTC-USD", "data": {"symbol": "BTC-USD"}},
            {"id": "tf", "type": "timeframe", "label": "15m", "data": {"timeframe": "15m"}},
            {"id": "htf", "type": "htf_filter", "label": "1h", "data": {"timeframe": "1h", "logic": "AND"}},
            {"id": "ema", "type": "indicator", "label": "EMA 20/50", "data": {"id": "ema_fast", "indicator_type": "EMA", "period": 20, "left": "ema_fast", "op": "crosses_above", "right": "ema_slow"}},
            {"id": "rsi", "type": "indicator", "label": "RSI > 55", "data": {"id": "rsi", "indicator_type": "RSI", "period": 14, "left": "rsi", "op": ">", "right": 55}},
            {"id": "and1", "type": "and", "label": "AND 1", "data": {"logic": "AND"}},
            {"id": "macd", "type": "indicator", "label": "MACD", "data": {"id": "macd", "indicator_type": "MACD", "left": "macd", "op": "crosses_above", "right": "macd_signal"}},
            {"id": "vwap", "type": "indicator", "label": "VWAP", "data": {"id": "vwap", "indicator_type": "VWAP", "left": "close", "op": ">", "right": "vwap"}},
            {"id": "and2", "type": "and", "label": "AND 2", "data": {"logic": "AND"}},
            {"id": "or1", "type": "or", "label": "OR", "data": {"logic": "OR"}},
            {"id": "long1", "type": "entry_long", "label": "Entry Long", "data": {"logic": "OR"}},
            {"id": "sl", "type": "stop_loss", "label": "SL", "data": {"sl_type": "PERCENT", "value": 1.5}},
            {"id": "tp", "type": "take_profit", "label": "TP", "data": {"tp_type": "PERCENT", "value": 3.0}},
            {"id": "ps", "type": "position_sizing", "label": "Risk", "data": {"risk_per_trade_pct": 1.0, "max_open_positions": 4}},
        ],
        "edges": [
            {"id": "e1", "source": "ema", "target": "and1"},
            {"id": "e2", "source": "rsi", "target": "and1"},
            {"id": "e3", "source": "macd", "target": "and2"},
            {"id": "e4", "source": "vwap", "target": "and2"},
            {"id": "e5", "source": "and1", "target": "or1"},
            {"id": "e6", "source": "and2", "target": "or1"},
            {"id": "e7", "source": "or1", "target": "long1"},
        ],
    }


def test_graph_to_dsl_nested_and_or_and_connection_validation():
    graph = VisualGraph.model_validate(_nested_or_graph())
    dsl, val = compile_graph_to_dsl(graph)
    assert val["is_valid"] is True
    assert dsl.entry.long_logic == "OR"
    assert len(dsl.entry.long_conditions) == 2
    assert dsl.market_scope.higher_timeframe_filter == "1h"

    # Self-loop & unsupported indicator rejection
    bad_graph = _nested_or_graph()
    bad_graph["nodes"].append({"id": "bad_ind", "type": "indicator", "label": "Ichimoku", "data": {"unsupported": True}})
    bad_graph["edges"].append({"id": "bad_e", "source": "ema", "target": "ema"})
    _, bad_val = compile_graph_to_dsl(VisualGraph.model_validate(bad_graph))
    assert bad_val["is_valid"] is False
    codes = {e["code"] for e in bad_val["errors"]}
    assert "SELF_LOOP" in codes
    assert "UNSUPPORTED_FEATURE" in codes


def test_sma_and_volume_deterministic_evaluation():
    t0 = 1_700_000_000
    candles = [
        NormalizedCandle(symbol="BTC-USD", timeframe="15m", time=t0 + i * 900, open=100 + i, high=102 + i, low=99 + i, close=101 + i, volume=250.0)
        for i in range(30)
    ]
    cfg = {
        "timeframe": "15m",
        "direction": "LONG",
        "indicators": {"sma_period": 10},
        "buy_logic": "AND",
        "buy_conditions": [
            {"left": "close", "op": ">", "right": "sma"},
            {"left": "volume", "op": ">", "right": 100},
        ],
        "sell_conditions": [],
    }
    sig, _, snap, _ = evaluate_strategy_on_candles(cfg, candles)
    assert sig == "BUY"
    assert snap["sma"] is not None
    assert snap["volume"] == 250.0


@pytest.mark.asyncio
async def test_visual_graph_api_save_reload_versioning_and_approval():
    uid = str(uuid.uuid4())
    tag = uuid.uuid4().hex[:8]
    async with AsyncSessionLocal() as db:
        db.add(
            User(
                id=uid,
                email=f"vis_{tag}@example.com",
                username=f"vis_{tag}",
                hashed_password=hash_password("StrongPass123!"),
                is_active=True,
                is_admin=False,
                role="USER",
                beta_status="APPROVED",
            )
        )
        await db.commit()
    hdr = {"Authorization": f"Bearer {create_access_token(uid)}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Graph-to-DSL endpoint
        g_res = await client.post("/api/apexpilot/strategies/graph-to-dsl", headers=hdr, json=_nested_or_graph())
        assert g_res.status_code == 200, g_res.text
        assert g_res.json()["validation"]["is_valid"] is True

        # 2. Save visual strategy draft
        c_res = await client.post(
            "/api/apexpilot/strategies",
            headers=hdr,
            json={
                "name": "Saved Visual Strategy",
                "author_mode": "VISUAL",
                "visual_graph": _nested_or_graph(),
                "auto_create_bot": False,
            },
        )
        assert c_res.status_code == 200, c_res.text
        strat = c_res.json()["strategy"]
        assert strat["visual_graph"] is not None
        assert strat["approval_status"] == "VALIDATED"

        # 3. Reload saved strategy & approve
        r_res = await client.get(f"/api/apexpilot/strategies/{strat['id']}", headers=hdr)
        assert r_res.status_code == 200
        assert len(r_res.json()["visual_graph"]["nodes"]) == 14

        a_res = await client.post(f"/api/apexpilot/strategies/{strat['id']}/approve", headers=hdr, json={})
        assert a_res.status_code == 200
        assert a_res.json()["strategy"]["approval_status"] == "APPROVED"
