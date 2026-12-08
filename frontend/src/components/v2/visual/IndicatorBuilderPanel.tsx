"use client";

import React from "react";
import { Plus, Trash2 } from "lucide-react";
import { SUPPORTED_OPERANDS, VALID_OPERATORS } from "@/components/v2/visual/graphTypes";

export interface ConditionRow {
  left: string;
  op: string;
  right: string | number;
  label?: string;
}

export interface HtfRuleRow {
  timeframe: string;
  logic: "AND" | "OR";
  long_conditions: ConditionRow[];
  short_conditions: ConditionRow[];
}

export interface IndicatorBuilderState {
  ema_fast: number;
  ema_slow: number;
  sma_period: number;
  rsi_period: number;
  bb_period: number;
  st_period: number;
  sr_lookback: number;
  long_logic: "AND" | "OR";
  short_logic: "AND" | "OR";
  long_conditions: ConditionRow[];
  short_conditions: ConditionRow[];
  htf_rules: HtfRuleRow[];
  trailing_stop_pct: string;
  max_open_positions: number;
  max_daily_trades: number;
  max_spread_bps: number;
  cooldown_minutes: number;
}

interface Props {
  state: IndicatorBuilderState;
  onChange: (next: IndicatorBuilderState) => void;
  accountBalance?: number;
  riskPct: number;
}

export default function IndicatorBuilderPanel({
  state,
  onChange,
  accountBalance = 100000,
  riskPct,
}: Props) {
  const estRiskUsd = ((riskPct / 100) * accountBalance).toFixed(2);

  const updateCond = (side: "long" | "short", idx: number, patch: Partial<ConditionRow>) => {
    const key = side === "long" ? "long_conditions" : "short_conditions";
    const next = state[key].map((c, i) => (i === idx ? { ...c, ...patch } : c));
    onChange({ ...state, [key]: next });
  };

  const addCond = (side: "long" | "short") => {
    const key = side === "long" ? "long_conditions" : "short_conditions";
    const row: ConditionRow =
      side === "long"
        ? { left: "rsi", op: ">", right: 55, label: "RSI > 55" }
        : { left: "rsi", op: "<", right: 45, label: "RSI < 45" };
    onChange({ ...state, [key]: [...state[key], row] });
  };

  const removeCond = (side: "long" | "short", idx: number) => {
    const key = side === "long" ? "long_conditions" : "short_conditions";
    onChange({ ...state, [key]: state[key].filter((_, i) => i !== idx) });
  };

  const addHtfRule = () => {
    onChange({
      ...state,
      htf_rules: [
        ...state.htf_rules,
        {
          timeframe: "1h",
          logic: "AND",
          long_conditions: [{ left: "close", op: ">", right: "ema_trend", label: "HTF Close > EMA Trend" }],
          short_conditions: [{ left: "close", op: "<", right: "ema_trend", label: "HTF Close < EMA Trend" }],
        },
      ],
    });
  };

  return (
    <div className="space-y-4 text-xs">
      {/* Supported Indicator Parameters */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5 bg-[#080b11] border border-[#1e293b] rounded-xl p-3">
        {[
          { k: "ema_fast", label: "EMA Fast" },
          { k: "ema_slow", label: "EMA Slow" },
          { k: "sma_period", label: "SMA Period" },
          { k: "rsi_period", label: "RSI Period" },
          { k: "bb_period", label: "BB Period" },
          { k: "st_period", label: "Supertrend" },
          { k: "sr_lookback", label: "SMC Lookback" },
        ].map((f) => (
          <div key={f.k}>
            <label className="block text-[10px] text-[#8492a6] mb-1">{f.label}</label>
            <input
              type="number"
              value={(state as any)[f.k]}
              onChange={(e) => onChange({ ...state, [f.k]: Number(e.target.value) })}
              className="w-full px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
            />
          </div>
        ))}
      </div>

      {/* Long & Short Condition Builders */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        {(["long", "short"] as const).map((side) => {
          const conds = side === "long" ? state.long_conditions : state.short_conditions;
          const logicKey = side === "long" ? "long_logic" : "short_logic";
          return (
            <div key={side} className="bg-[#080b11] border border-[#1e293b] rounded-xl p-3 space-y-2.5">
              <div className="flex items-center justify-between">
                <span className={`font-semibold uppercase text-[11px] ${side === "long" ? "text-emerald-400" : "text-red-400"}`}>
                  {side === "long" ? "Entry Long Conditions" : "Entry Short Conditions"}
                </span>
                <div className="flex items-center gap-2">
                  <select
                    value={state[logicKey]}
                    onChange={(e) => onChange({ ...state, [logicKey]: e.target.value as "AND" | "OR" })}
                    className="px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white"
                  >
                    <option value="AND">AND (All)</option>
                    <option value="OR">OR (Any)</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => addCond(side)}
                    className="px-2 py-1 rounded bg-terminal-accent/20 text-terminal-accent border border-terminal-accent/40 flex items-center gap-1"
                  >
                    <Plus className="w-3 h-3" /> Add
                  </button>
                </div>
              </div>
              {conds.map((c, idx) => (
                <div key={idx} className="flex flex-wrap items-center gap-1.5">
                  <select
                    value={c.left}
                    onChange={(e) => updateCond(side, idx, { left: e.target.value })}
                    className="flex-1 min-w-[100px] px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
                  >
                    {SUPPORTED_OPERANDS.map((op) => (
                      <option key={op} value={op}>{op}</option>
                    ))}
                  </select>
                  <select
                    value={c.op}
                    onChange={(e) => updateCond(side, idx, { op: e.target.value })}
                    className="px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
                  >
                    {VALID_OPERATORS.map((op) => (
                      <option key={op} value={op}>{op}</option>
                    ))}
                  </select>
                  <input
                    value={String(c.right)}
                    onChange={(e) => {
                      const raw = e.target.value;
                      const num = Number(raw);
                      updateCond(side, idx, { right: raw !== "" && !Number.isNaN(num) ? num : raw });
                    }}
                    className="w-24 px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
                  />
                  <button
                    type="button"
                    onClick={() => removeCond(side, idx)}
                    className="p-1 rounded text-red-400 hover:bg-red-500/20"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          );
        })}
      </div>

      {/* Multi-HTF Rules & Risk Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div className="bg-[#080b11] border border-[#1e293b] rounded-xl p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-white text-[11px] uppercase">Higher-Timeframe Confirmation Rules</span>
            <button
              type="button"
              onClick={addHtfRule}
              className="px-2 py-1 rounded bg-terminal-accent/20 text-terminal-accent border border-terminal-accent/40 flex items-center gap-1"
            >
              <Plus className="w-3 h-3" /> Add HTF
            </button>
          </div>
          {state.htf_rules.length === 0 ? (
            <div className="text-[#8492a6]">No HTF confirmation rules configured.</div>
          ) : (
            state.htf_rules.map((hr, idx) => (
              <div key={idx} className="flex items-center gap-2 bg-[#141b29] p-2 rounded border border-[#1e293b]">
                <select
                  value={hr.timeframe}
                  onChange={(e) => {
                    const next = state.htf_rules.map((r, i) => (i === idx ? { ...r, timeframe: e.target.value } : r));
                    onChange({ ...state, htf_rules: next });
                  }}
                  className="px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white"
                >
                  {["1h", "4h", "1d"].map((tf) => (
                    <option key={tf} value={tf}>{tf}</option>
                  ))}
                </select>
                <select
                  value={hr.logic}
                  onChange={(e) => {
                    const next = state.htf_rules.map((r, i) => (i === idx ? { ...r, logic: e.target.value as "AND" | "OR" } : r));
                    onChange({ ...state, htf_rules: next });
                  }}
                  className="px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white"
                >
                  <option value="AND">AND</option>
                  <option value="OR">OR</option>
                </select>
                <span className="text-[#8492a6] flex-1 truncate">Close vs EMA Trend (No-Lookahead)</span>
                <button
                  type="button"
                  onClick={() => onChange({ ...state, htf_rules: state.htf_rules.filter((_, i) => i !== idx) })}
                  className="text-red-400 p-1"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))
          )}
        </div>

        <div className="bg-[#080b11] border border-[#1e293b] rounded-xl p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-white text-[11px] uppercase">Risk Management</span>
            <span className="font-mono text-amber-300">Est. Risk: ${estRiskUsd}</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
            <div>
              <label className="block text-[10px] text-[#8492a6]">Trailing Stop %</label>
              <input
                value={state.trailing_stop_pct}
                onChange={(e) => onChange({ ...state, trailing_stop_pct: e.target.value })}
                placeholder="Optional"
                className="w-full px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] text-[#8492a6]">Max Open Pos</label>
              <input
                type="number"
                value={state.max_open_positions}
                onChange={(e) => onChange({ ...state, max_open_positions: Number(e.target.value) })}
                className="w-full px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-[10px] text-[#8492a6]">Max Daily Trades</label>
              <input
                type="number"
                value={state.max_daily_trades}
                onChange={(e) => onChange({ ...state, max_daily_trades: Number(e.target.value) })}
                className="w-full px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] text-white font-mono"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
