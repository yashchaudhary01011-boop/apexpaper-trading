"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Sparkles,
  Workflow,
  Sliders,
  Code2,
  CheckCircle2,
  AlertTriangle,
  Save,
  Layers,
  ShieldCheck,
  FlaskConical,
  RefreshCw,
} from "lucide-react";
import dynamic from "next/dynamic";
import { api } from "@/lib/api";
import { Instrument } from "@/types/trading";
import { PlannedBadge, SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";
import { createDefaultVisualGraph, VisualGraph } from "@/components/v2/visual/graphTypes";
import type { IndicatorBuilderState } from "@/components/v2/visual/IndicatorBuilderPanel";
import { DEFAULT_CODE_LAB_TEMPLATE } from "@/components/v2/CodeLabEditor";

const VisualStrategyCanvas = dynamic(() => import("@/components/v2/visual/VisualStrategyCanvas"), { ssr: false });
const IndicatorBuilderPanel = dynamic(() => import("@/components/v2/visual/IndicatorBuilderPanel"), { ssr: false });
const CodeLabEditor = dynamic(() => import("@/components/v2/CodeLabEditor"), { ssr: false });

type LabMode = "visual" | "indicator" | "ai" | "code";

interface Props {
  instruments: Instrument[];
  initialPrompt?: string;
  isBeginner?: boolean;
  onStrategySaved?: () => void;
  onSendToBacktest?: () => void;
}

export default function StrategyLabView({
  instruments,
  initialPrompt,
  isBeginner = false,
  onStrategySaved,
  onSendToBacktest,
}: Props) {
  const [mode, setMode] = useState<LabMode>("visual");
  const [savedList, setSavedList] = useState<any[]>([]);
  const [selectedSavedId, setSelectedSavedId] = useState<string>("");

  const [name, setName] = useState("EMA+RSI OR MACD+VWAP Strategy");
  const [symbol, setSymbol] = useState("BTC-USD");
  const [timeframe, setTimeframe] = useState("15m");
  const [prompt, setPrompt] = useState(
    initialPrompt ||
      "Create a Gold MCX intraday strategy using EMA 20 and EMA 50, liquidity sweep, BOS confirmation, 15-minute entry timeframe, 1% risk and 1:2.5 risk-reward."
  );
  const [slPct, setSlPct] = useState("1.5");
  const [tpPct, setTpPct] = useState("3.0");
  const [riskPct, setRiskPct] = useState("1.0");
  const [direction, setDirection] = useState<"BOTH" | "LONG" | "SHORT">("BOTH");
  const [pythonCode, setPythonCode] = useState<string>(DEFAULT_CODE_LAB_TEMPLATE);

  // Visual Canvas state + Undo/Redo
  const [visualGraph, setVisualGraph] = useState<VisualGraph>(() => createDefaultVisualGraph());
  const [history, setHistory] = useState<VisualGraph[]>([]);
  const [future, setFuture] = useState<VisualGraph[]>([]);

  // Indicator Builder state
  const [indState, setIndState] = useState<IndicatorBuilderState>({
    ema_fast: 20,
    ema_slow: 50,
    sma_period: 20,
    rsi_period: 14,
    bb_period: 20,
    st_period: 10,
    sr_lookback: 20,
    long_logic: "AND",
    short_logic: "AND",
    long_conditions: [
      { left: "ema_fast", op: "crosses_above", right: "ema_slow", label: "EMA Fast crosses above EMA Slow" },
      { left: "rsi", op: ">", right: 55, label: "RSI > 55" },
    ],
    short_conditions: [
      { left: "ema_fast", op: "crosses_below", right: "ema_slow", label: "EMA Fast crosses below EMA Slow" },
    ],
    htf_rules: [{ timeframe: "1h", logic: "AND", long_conditions: [{ left: "close", op: ">", right: "ema_trend" }], short_conditions: [{ left: "close", op: "<", right: "ema_trend" }] }],
    trailing_stop_pct: "",
    max_open_positions: 5,
    max_daily_trades: 20,
    max_spread_bps: 35,
    cooldown_minutes: 30,
  });

  const [archResult, setArchResult] = useState<any>(null);
  const [compiledFromGraph, setCompiledFromGraph] = useState<any>(null);
  const [validationResult, setValidationResult] = useState<any>(null);
  const [savedStrategy, setSavedStrategy] = useState<any>(null);
  const [generating, setGenerating] = useState(false);
  const [validating, setValidating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const loadSavedStrategies = useCallback(async () => {
    try {
      const list = await api.getStrategies();
      setSavedList(list || []);
    } catch {
      // ignore transient errors
    }
  }, []);

  useEffect(() => {
    loadSavedStrategies();
  }, [loadSavedStrategies]);

  useEffect(() => {
    if (initialPrompt) {
      setPrompt(initialPrompt);
      setMode("ai");
    }
  }, [initialPrompt]);

  const handleGraphChange = (next: VisualGraph, recordHistory = false) => {
    if (recordHistory) {
      setHistory((prev) => [...prev.slice(-20), visualGraph]);
      setFuture([]);
    }
    setVisualGraph({ ...next, name });
    setCompiledFromGraph(null);
  };

  const handleUndo = () => {
    if (history.length === 0) return;
    const prev = history[history.length - 1];
    setFuture((f) => [visualGraph, ...f]);
    setHistory((h) => h.slice(0, -1));
    setVisualGraph(prev);
  };

  const handleRedo = () => {
    if (future.length === 0) return;
    const next = future[0];
    setHistory((h) => [...h, visualGraph]);
    setFuture((f) => f.slice(1));
    setVisualGraph(next);
  };

  const handleSelectSavedStrategy = (id: string) => {
    setSelectedSavedId(id);
    const s = savedList.find((item) => item.id === id);
    if (!s) return;
    setSavedStrategy(s);
    setName(s.name);
    if (s.dsl?.market_scope?.instruments?.[0]) setSymbol(s.dsl.market_scope.instruments[0]);
    if (s.dsl?.market_scope?.entry_timeframe) setTimeframe(s.dsl.market_scope.entry_timeframe);
    if (s.config?.sl_pct) setSlPct(String(s.config.sl_pct));
    if (s.config?.tp_pct) setTpPct(String(s.config.tp_pct));
    if (s.config?.risk_per_trade_pct) setRiskPct(String(s.config.risk_per_trade_pct));
    if (s.dsl?.python_code || s.config?.python_code) {
      setPythonCode(s.dsl?.python_code || s.config?.python_code);
      setMode("code");
    } else if (s.visual_graph) {
      setVisualGraph(s.visual_graph);
      setMode("visual");
    }
    setInfoMsg(`Loaded "${s.name}" (v${s.version}, ${s.approval_status}).`);
  };

  const dslPreview = useMemo(() => {
    if (mode === "visual" && compiledFromGraph?.dsl) return compiledFromGraph.dsl;
    if (mode === "ai" && archResult?.dsl) return archResult.dsl;

    return {
      dsl_version: "2.0",
      metadata: { name, author_mode: mode === "code" ? "CODE_LAB" : mode.toUpperCase() },
      ...(mode === "code" ? { python_code: pythonCode } : {}),
      market_scope: {
        market: "MULTI_ASSET",
        instruments: [symbol],
        entry_timeframe: timeframe,
        higher_timeframe_filter: indState.htf_rules[0]?.timeframe || null,
        htf_rules: indState.htf_rules.length ? indState.htf_rules : null,
        session: "24/7",
      },
      indicators: [
        { id: "ema_fast", type: "EMA", params: { period: indState.ema_fast } },
        { id: "ema_slow", type: "EMA", params: { period: indState.ema_slow } },
        { id: "sma", type: "SMA", params: { period: indState.sma_period } },
        { id: "rsi", type: "RSI", params: { period: indState.rsi_period } },
        { id: "bb", type: "BB", params: { period: indState.bb_period, mult: 2.0 } },
        { id: "supertrend", type: "SUPERTREND", params: { period: indState.st_period, mult: 3.0 } },
        { id: "smc", type: "SMC", params: { lookback: indState.sr_lookback } },
      ],
      entry: {
        direction,
        long_logic: indState.long_logic,
        long_conditions: indState.long_conditions,
        short_logic: indState.short_logic,
        short_conditions: indState.short_conditions,
      },
      exit: {
        signal_exit_enabled: true,
        stop_loss: { type: "PERCENT", value: Number(slPct) || 1.5 },
        take_profit: { type: "PERCENT", value: Number(tpPct) || 3.0 },
        trailing_stop_pct: indState.trailing_stop_pct ? Number(indState.trailing_stop_pct) : null,
      },
      position_sizing: { mode: "RISK_PERCENT", risk_per_trade_pct: Number(riskPct) || 1.0, max_leverage: 5.0 },
      risk_constraints: {
        max_open_positions: indState.max_open_positions,
        max_daily_trades: indState.max_daily_trades,
        max_spread_bps: indState.max_spread_bps,
        cooldown_minutes_after_loss: indState.cooldown_minutes,
      },
      execution_preferences: { order_type: "MARKET", execution_mode: "PAPER_TRADING" },
      lifecycle: {
        version: savedStrategy?.version || 1,
        status: savedStrategy?.approval_status || (validationResult?.is_valid ? "VALIDATED" : "DRAFT"),
      },
    };
  }, [mode, compiledFromGraph, archResult, name, symbol, timeframe, indState, direction, slPct, tpPct, riskPct, savedStrategy, validationResult, pythonCode]);

  const handleGenerateAI = async () => {
    if (!prompt.trim()) return;
    setGenerating(true);
    setErrorMsg(null);
    try {
      const res = await api.architectStrategy({ prompt, strategy_name: name });
      if (res.status === "PROVIDER_ERROR" || res.error) {
        setErrorMsg(res.error || "AI provider unavailable.");
        return;
      }
      setArchResult(res);
      setValidationResult(res.validation);
      setInfoMsg(`Generated via ${res.provider}.`);
    } catch (err: any) {
      setErrorMsg(err?.message || "Generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const handleValidate = async () => {
    setValidating(true);
    setErrorMsg(null);
    try {
      if (mode === "visual") {
        const res = await api.graphToDsl({ ...visualGraph, name });
        setCompiledFromGraph(res);
        setValidationResult(res.validation);
        setInfoMsg(`Visual Graph compiled to DSL v2.0 (${res.validation.status}).`);
      } else {
        const res = await api.validateStrategy({ dsl: dslPreview });
        setValidationResult(res);
        setInfoMsg(`Deterministic validation: ${res.status}`);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Validation failed.");
    } finally {
      setValidating(false);
    }
  };

  const handleSaveDraft = async () => {
    setSaving(true);
    setErrorMsg(null);
    try {
      const payload =
        mode === "visual"
          ? {
              name: name.trim() || "Visual Strategy",
              description: visualGraph.description,
              author_mode: "VISUAL",
              visual_graph: { ...visualGraph, name },
              symbols: [symbol],
              auto_create_bot: false,
            }
          : {
              name: name.trim() || "Indicator Strategy",
              description: archResult?.explanation_en || `${mode.toUpperCase()} strategy`,
              source_prompt: mode === "ai" ? prompt : null,
              author_mode: mode === "ai" ? "AI_ARCHITECT" : "INDICATOR",
              dsl: dslPreview,
              symbols: [symbol],
              auto_create_bot: false,
            };

      const res = savedStrategy?.id
        ? await api.updateStrategy(savedStrategy.id, { ...payload, change_note: `Updated in ${mode}` })
        : await api.createStrategy(payload);

      const nextStrat = res.strategy || res;
      setSavedStrategy(nextStrat);
      setSelectedSavedId(nextStrat.id);
      setInfoMsg(`Saved "${nextStrat.name}" v${nextStrat.version} (${nextStrat.approval_status}).`);
      loadSavedStrategies();
      onStrategySaved?.();
    } catch (err: any) {
      setErrorMsg(err?.message || "Failed to save strategy.");
    } finally {
      setSaving(false);
    }
  };

  const handleApprove = async () => {
    if (!savedStrategy?.id) return;
    setApproving(true);
    setErrorMsg(null);
    try {
      const res = await api.approveStrategy(savedStrategy.id, "Approved in Strategy Lab");
      setSavedStrategy(res.strategy);
      setValidationResult(res.validation);
      setInfoMsg(`Strategy v${res.strategy.version} APPROVED & ready for backtesting.`);
      loadSavedStrategies();
    } catch (err: any) {
      setErrorMsg(err?.message || "Approval failed deterministic validation.");
    } finally {
      setApproving(false);
    }
  };

  const modes: { id: LabMode; label: string; icon: React.ReactNode; supported: boolean }[] = [
    { id: "visual", label: "Visual Builder", icon: <Workflow className="w-3.5 h-3.5" />, supported: true },
    { id: "indicator", label: "Indicator Builder", icon: <Sliders className="w-3.5 h-3.5" />, supported: true },
    { id: "ai", label: isBeginner ? "AI Helper" : "AI Architect", icon: <Sparkles className="w-3.5 h-3.5" />, supported: true },
    { id: "code", label: isBeginner ? "Code Lab (Advanced)" : "Code Lab", icon: <Code2 className="w-3.5 h-3.5" />, supported: true },
  ];

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <SurfaceCard>
        <SectionHeader
          title={isBeginner ? "Strategy Builder — Create Your Trading Rules" : "Strategy Lab — Visual, Indicator & AI Builder"}
          subtitle={
            isBeginner
              ? "Pick when to BUY, when to SELL, and set your Stop-Loss protection — tested with virtual money only."
              : "Single-source Strategy DSL v2.0 compiler, deterministic validator, versioning & approval"
          }
          badge={<StatusBadge label="VIRTUAL MONEY ONLY" tone="accent" />}
          right={
            <div className="flex flex-wrap items-center gap-1.5">
              <select
                value={selectedSavedId}
                onChange={(e) => handleSelectSavedStrategy(e.target.value)}
                className="px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white max-w-[190px]"
              >
                <option value="">Load Saved Strategy...</option>
                {savedList.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} (v{s.version})
                  </option>
                ))}
              </select>
              {modes.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setMode(m.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 border transition ${
                    mode === m.id
                      ? "bg-terminal-accent/20 text-white border-terminal-accent"
                      : "bg-[#141b29] text-[#8492a6] border-[#1e293b] hover:text-white"
                  }`}
                >
                  {m.icon}
                  <span>{m.label}</span>
                  {!m.supported && <PlannedBadge label="Planned" />}
                </button>
              ))}
            </div>
          }
        />

        {/* Top Strategy Metadata & Action Bar */}
        <div className="grid grid-cols-2 sm:grid-cols-6 gap-2.5 mt-4 text-xs">
          <div className="col-span-2">
            <label className="block text-[#8492a6] mb-1">Strategy Name</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
            />
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Instrument</label>
            <select
              value={symbol}
              onChange={(e) => setSymbol(e.target.value)}
              className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
            >
              {(instruments.length ? instruments : [{ symbol: "BTC-USD" }, { symbol: "GOLD-MCX" }, { symbol: "NIFTY50" }]).map((i) => (
                <option key={i.symbol} value={i.symbol}>{i.symbol}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Timeframe</label>
            <select
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value)}
              className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
            >
              {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                <option key={tf} value={tf}>{tf}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">SL % / TP %</label>
            <div className="flex gap-1">
              <input type="number" step="0.1" value={slPct} onChange={(e) => setSlPct(e.target.value)} className="w-1/2 px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              <input type="number" step="0.1" value={tpPct} onChange={(e) => setTpPct(e.target.value)} className="w-1/2 px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
            </div>
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Risk % / Dir</label>
            <div className="flex gap-1">
              <input type="number" step="0.1" value={riskPct} onChange={(e) => setRiskPct(e.target.value)} className="w-1/2 px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              <select value={direction} onChange={(e) => setDirection(e.target.value as any)} className="w-1/2 px-1 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white">
                <option value="BOTH">BOTH</option>
                <option value="LONG">LONG</option>
                <option value="SHORT">SHORT</option>
              </select>
            </div>
          </div>
        </div>

        {/* Mode Workspace */}
        <div className="mt-4">
          {mode === "visual" && (
            <VisualStrategyCanvas
              graph={visualGraph}
              instruments={instruments}
              onChangeGraph={handleGraphChange}
              onUndo={handleUndo}
              onRedo={handleRedo}
              canUndo={history.length > 0}
              canRedo={future.length > 0}
            />
          )}

          {mode === "indicator" && (
            <IndicatorBuilderPanel
              state={indState}
              onChange={setIndState}
              riskPct={Number(riskPct) || 1.0}
            />
          )}

          {mode === "ai" && (
            <div className="bg-[#141b29] border border-[#1e293b] rounded-xl p-4 space-y-3 text-xs">
              <textarea
                rows={4}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                className="w-full p-3 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
              />
              <button
                type="button"
                disabled={generating}
                onClick={handleGenerateAI}
                className="px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white font-semibold flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5" />
                {generating ? "Generating..." : "Generate Strategy"}
              </button>
              {archResult?.explanation_en && (
                <p className="text-[#cbd5e1] bg-[#080b11] p-3 rounded-lg border border-blue-500/30">{archResult.explanation_en}</p>
              )}
            </div>
          )}

          {mode === "code" && (
            <CodeLabEditor
              code={pythonCode}
              onChangeCode={setPythonCode}
              symbol={symbol}
              timeframe={timeframe}
            />
          )}
        </div>

        {/* Action Toolbar */}
        <div className="mt-4 flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            disabled={validating}
            onClick={handleValidate}
            className="px-3.5 py-2 rounded-lg bg-[#1b2436] hover:bg-[#253147] border border-[#334155] text-white font-semibold flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${validating ? "animate-spin" : ""}`} />
            {validating ? "Validating..." : "Validate & Compile DSL"}
          </button>

          <button
            type="button"
            disabled={saving}
            onClick={handleSaveDraft}
            className="px-3.5 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white font-semibold flex items-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" />
            {saving ? "Saving..." : savedStrategy ? `Save New Version (v${savedStrategy.version + 1})` : "Save Draft"}
          </button>

          {savedStrategy && savedStrategy.approval_status !== "APPROVED" && (
            <button
              type="button"
              disabled={approving}
              onClick={handleApprove}
              className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold flex items-center gap-1.5"
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              {approving ? "Approving..." : `Approve v${savedStrategy.version}`}
            </button>
          )}

          {onSendToBacktest && (
            <button
              type="button"
              onClick={onSendToBacktest}
              className="px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold flex items-center gap-1.5"
            >
              <FlaskConical className="w-3.5 h-3.5" />
              Open Backtest Center
            </button>
          )}
        </div>

        {/* Bottom: DSL Preview & Validation Diagnostics */}
        <div className="mt-4 grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
          <div className="bg-[#141b29] border border-[#1e293b] rounded-xl p-3 space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-white flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-terminal-accent" />
                Strategy DSL v2.0 Output
              </span>
              <StatusBadge
                label={savedStrategy?.approval_status || validationResult?.status || "DRAFT"}
                tone={validationResult?.is_valid ? "bull" : "warn"}
              />
            </div>
            <pre className="p-2.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-[10px] font-mono text-[#cbd5e1] overflow-auto max-h-52">
              {JSON.stringify(dslPreview, null, 2)}
            </pre>
          </div>

          <div className="bg-[#141b29] border border-[#1e293b] rounded-xl p-3 space-y-2">
            <div className="font-semibold text-white">Deterministic Validation Diagnostics</div>
            {errorMsg && (
              <div className="p-2 rounded bg-red-500/10 border border-red-500/30 text-red-300 flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 shrink-0" />
                {errorMsg}
              </div>
            )}
            {infoMsg && (
              <div className="p-2 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                {infoMsg}
              </div>
            )}
            {validationResult?.errors?.map((err: any, idx: number) => (
              <div key={idx} className="p-2 rounded bg-red-500/10 border border-red-500/30 text-red-200">
                <div className="font-mono font-semibold">[{err.code}] {err.field}</div>
                <div>{err.explanation}</div>
              </div>
            ))}
            {(!validationResult || validationResult?.errors?.length === 0) && !errorMsg && !infoMsg && (
              <div className="text-[#8492a6] py-6 text-center">
                Click &quot;Validate &amp; Compile DSL&quot; to run deterministic schema, operand, HTF, and risk checks.
              </div>
            )}
          </div>
        </div>
      </SurfaceCard>
    </div>
  );
}
