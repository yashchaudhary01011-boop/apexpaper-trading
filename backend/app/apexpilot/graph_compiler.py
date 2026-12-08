"""Deterministic Visual Strategy Graph -> StrategyDSLv2 Compiler & Connection Validator."""
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, Field

from app.apexpilot.dsl_v2 import (
    DSLCondition,
    DSLConditionGroup,
    DSLEntryRules,
    DSLExecutionPreferences,
    DSLExitRules,
    DSLHigherTimeframeConfig,
    DSLIndicatorSpec,
    DSLMarketScope,
    DSLMetadata,
    DSLPositionSizing,
    DSLRiskConstraints,
    DSLStopLoss,
    DSLTakeProfit,
    StrategyDSLv2,
)
from app.apexpilot.validator import validate_strategy_dsl

ALLOWED_NODE_TYPES = {
    "market",
    "instrument",
    "timeframe",
    "indicator",
    "price_condition",
    "volume_condition",
    "and",
    "or",
    "condition_group",
    "htf_filter",
    "entry_long",
    "entry_short",
    "stop_loss",
    "take_profit",
    "trailing_stop",
    "position_sizing",
    "exit",
    "end",
}


class VisualNode(BaseModel):
    id: str
    type: str
    label: str = ""
    x: float = 0.0
    y: float = 0.0
    data: Dict[str, Any] = Field(default_factory=dict)


class VisualEdge(BaseModel):
    id: str
    source: str
    target: str


class VisualGraph(BaseModel):
    name: str = "Visual Strategy"
    description: str = ""
    nodes: List[VisualNode] = Field(default_factory=list)
    edges: List[VisualEdge] = Field(default_factory=list)


def validate_graph_connections(graph: VisualGraph) -> List[Dict[str, str]]:
    errors: List[Dict[str, str]] = []
    node_map = {n.id: n for n in graph.nodes}
    for n in graph.nodes:
        if n.type not in ALLOWED_NODE_TYPES:
            errors.append({"node_id": n.id, "code": "UNKNOWN_NODE_TYPE", "message": f"Unsupported node type '{n.type}'."})
    for e in graph.edges:
        if e.source not in node_map or e.target not in node_map:
            errors.append({"edge_id": e.id, "code": "DANGLING_EDGE", "message": f"Edge '{e.id}' references missing node."})
        elif e.source == e.target:
            errors.append({"edge_id": e.id, "code": "SELF_LOOP", "message": f"Node '{e.source}' cannot connect to itself."})
    return errors


def _node_to_condition(node: VisualNode) -> Optional[DSLCondition]:
    d = node.data or {}
    left = d.get("left")
    op = d.get("op", ">")
    right = d.get("right")
    if left is None or right is None:
        return None
    return DSLCondition(
        left=left,
        op=str(op),
        right=right,
        label=d.get("label") or node.label or f"{left} {op} {right}",
    )


def _build_group_from_node(
    node_id: str,
    node_map: Dict[str, VisualNode],
    incoming_map: Dict[str, List[str]],
    visited: set[str],
) -> Optional[Any]:
    if node_id in visited or node_id not in node_map:
        return None
    visited.add(node_id)
    node = node_map[node_id]

    if node.type in ("and", "or", "condition_group"):
        logic = "OR" if (node.type == "or" or str(node.data.get("logic", "AND")).upper() == "OR") else "AND"
        children: List[Any] = []
        for src_id in incoming_map.get(node_id, []):
            sub = _build_group_from_node(src_id, node_map, incoming_map, set(visited))
            if sub is not None:
                children.append(sub)
        if not children:
            return None
        return DSLConditionGroup(logic=logic, conditions=children)

    if node.type in ("indicator", "price_condition", "volume_condition"):
        return _node_to_condition(node)

    # Pass-through from upstream condition/logic nodes
    collected: List[Any] = []
    for src_id in incoming_map.get(node_id, []):
        sub = _build_group_from_node(src_id, node_map, incoming_map, set(visited))
        if sub is not None:
            collected.append(sub)
    if len(collected) == 1:
        return collected[0]
    if len(collected) > 1:
        return DSLConditionGroup(logic="AND", conditions=collected)
    return None


def compile_graph_to_dsl(graph: VisualGraph) -> Tuple[StrategyDSLv2, Dict[str, Any]]:
    """Compile a VisualGraph into a validated StrategyDSLv2 + validation summary."""
    conn_errors = validate_graph_connections(graph)
    node_map = {n.id: n for n in graph.nodes}
    incoming_map: Dict[str, List[str]] = {}
    for e in graph.edges:
        incoming_map.setdefault(e.target, []).append(e.source)

    market = "MULTI_ASSET"
    instruments: List[str] = []
    entry_tf = "15m"
    session = "24/7"
    indicators: List[DSLIndicatorSpec] = []
    htf_rules: List[DSLHigherTimeframeConfig] = []
    sl_val = 1.5
    sl_type: Literal["PERCENT", "ATR", "FIXED"] = "PERCENT"
    tp_val = 3.0
    tp_type: Literal["PERCENT", "RR_MULTIPLE", "ATR"] = "PERCENT"
    trailing_pct: Optional[float] = None
    risk_pct = 1.0
    max_lev = 5.0
    sizing_mode: Literal["RISK_PERCENT", "FIXED_NOTIONAL", "FIXED_QTY"] = "RISK_PERCENT"
    max_open_pos = 5
    max_daily_trades = 20
    max_spread_bps = 35.0
    cooldown_min = 30
    unsupported: List[str] = []

    long_conditions: List[Any] = []
    short_conditions: List[Any] = []
    long_logic = "AND"
    short_logic = "AND"
    has_long = False
    has_short = False

    for n in graph.nodes:
        d = n.data or {}
        if d.get("unsupported"):
            unsupported.append(f"{n.label or n.type}: unsupported indicator/feature")
        if n.type == "market":
            market = str(d.get("market", "MULTI_ASSET"))
            session = str(d.get("session", "24/7"))
        elif n.type == "instrument":
            sym = d.get("symbol")
            if sym and sym not in instruments:
                instruments.append(str(sym))
        elif n.type == "timeframe":
            entry_tf = str(d.get("timeframe", "15m"))
        elif n.type == "indicator":
            ind_id = str(d.get("id") or d.get("left") or "ema_fast")
            ind_type = str(d.get("indicator_type", "EMA")).upper()
            params = dict(d.get("params", {}))
            if not params and d.get("period") is not None:
                params["period"] = int(d["period"])
            indicators.append(DSLIndicatorSpec(id=ind_id, type=ind_type, params=params))
        elif n.type == "htf_filter":
            htf_rules.append(
                DSLHigherTimeframeConfig(
                    timeframe=str(d.get("timeframe", "1h")),
                    logic=str(d.get("logic", "AND")).upper(),
                    long_conditions=[DSLCondition(**c) for c in d.get("long_conditions", [])] if d.get("long_conditions") else [],
                    short_conditions=[DSLCondition(**c) for c in d.get("short_conditions", [])] if d.get("short_conditions") else [],
                )
            )
        elif n.type == "stop_loss":
            sl_val = float(d.get("value", 1.5))
            sl_type = str(d.get("sl_type", "PERCENT")).upper()  # type: ignore[assignment]
        elif n.type == "take_profit":
            tp_val = float(d.get("value", 3.0))
            tp_type = str(d.get("tp_type", "PERCENT")).upper()  # type: ignore[assignment]
        elif n.type == "trailing_stop":
            trailing_pct = float(d.get("value", 1.0)) if d.get("enabled", True) else None
        elif n.type == "position_sizing":
            sizing_mode = str(d.get("mode", "RISK_PERCENT")).upper()  # type: ignore[assignment]
            risk_pct = float(d.get("risk_per_trade_pct", 1.0))
            max_lev = float(d.get("max_leverage", 5.0))
            max_open_pos = int(d.get("max_open_positions", 5))
            max_daily_trades = int(d.get("max_daily_trades", 20))
            max_spread_bps = float(d.get("max_spread_bps", 35.0))
            cooldown_min = int(d.get("cooldown_minutes_after_loss", 30))
        elif n.type == "entry_long":
            has_long = True
            long_logic = str(d.get("logic", "AND")).upper()
            for src_id in incoming_map.get(n.id, []):
                grp = _build_group_from_node(src_id, node_map, incoming_map, set())
                if grp is not None:
                    if isinstance(grp, DSLConditionGroup) and len(incoming_map.get(n.id, [])) == 1:
                        long_logic = grp.logic
                        long_conditions.extend(grp.conditions)
                    else:
                        long_conditions.append(grp)
        elif n.type == "entry_short":
            has_short = True
            short_logic = str(d.get("logic", "AND")).upper()
            for src_id in incoming_map.get(n.id, []):
                grp = _build_group_from_node(src_id, node_map, incoming_map, set())
                if grp is not None:
                    if isinstance(grp, DSLConditionGroup) and len(incoming_map.get(n.id, [])) == 1:
                        short_logic = grp.logic
                        short_conditions.extend(grp.conditions)
                    else:
                        short_conditions.append(grp)

    direction: Literal["BOTH", "LONG", "SHORT"] = (
        "BOTH" if (has_long and has_short) else ("LONG" if has_long else ("SHORT" if has_short else "BOTH"))
    )

    dsl = StrategyDSLv2(
        metadata=DSLMetadata(
            name=graph.name or "Visual Strategy",
            description=graph.description,
            author_mode="VISUAL",
        ),
        market_scope=DSLMarketScope(
            market=market,
            instruments=instruments or ["BTC-USD"],
            entry_timeframe=entry_tf,
            higher_timeframe_filter=htf_rules[0].timeframe if htf_rules else None,
            htf_rules=htf_rules or None,
            session=session,
        ),
        indicators=indicators,
        entry=DSLEntryRules(
            direction=direction,
            long_logic=long_logic,
            long_conditions=long_conditions,
            short_logic=short_logic,
            short_conditions=short_conditions,
        ),
        exit=DSLExitRules(
            stop_loss=DSLStopLoss(type=sl_type, value=sl_val),
            take_profit=DSLTakeProfit(type=tp_type, value=tp_val),
            trailing_stop_pct=trailing_pct,
        ),
        position_sizing=DSLPositionSizing(
            mode=sizing_mode,
            risk_per_trade_pct=risk_pct,
            max_leverage=max_lev,
        ),
        risk_constraints=DSLRiskConstraints(
            max_open_positions=max_open_pos,
            max_daily_trades=max_daily_trades,
            max_spread_bps=max_spread_bps,
            cooldown_minutes_after_loss=cooldown_min,
        ),
        execution_preferences=DSLExecutionPreferences(execution_mode="PAPER_TRADING"),
        unsupported_requests=unsupported,
    )
    validation = validate_strategy_dsl(dsl).model_dump()
    if conn_errors:
        validation["is_valid"] = False
        validation["status"] = "INVALID"
        validation["errors"].extend(
            {
                "field": "visual_graph",
                "code": ce["code"],
                "explanation": ce["message"],
                "suggested_correction": "Fix node connection or remove unsupported node.",
            }
            for ce in conn_errors
        )
    return dsl, validation
