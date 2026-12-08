"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bot,
  Play,
  Pause,
  Square,
  Copy,
  Trash2,
  Sparkles,
  FlaskConical,
  Radio,
  BarChart3,
  BookMarked,
  ShieldAlert,
  MessageSquare,
  CheckCircle2,
  AlertTriangle,
  History,
  Send,
} from "lucide-react";
import { api } from "@/lib/api";
import { TradingAccount } from "@/types/trading";

type SubTab = "bots" | "builder" | "prebuilt" | "backtest" | "signals" | "performance";

interface Props {
  activeAccount: TradingAccount;
  onSelectSymbolAndOpenChart: (symbol: string) => void;
}

export default function ApexPilotView({ activeAccount, onSelectSymbolAndOpenChart }: Props) {
  const [tab, setTab] = useState<SubTab>("bots");
  const [dashboard, setDashboard] = useState<any>(null);
  const [bots, setBots] = useState<any[]>([]);
  const [strategies, setStrategies] = useState<any[]>([]);
  const [prebuilt, setPrebuilt] = useState<any[]>([]);
  const [signals, setSignals] = useState<any[]>([]);
  const [compatPairs, setCompatPairs] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  // Strategy Builder State
  const [prompt, setPrompt] = useState(
    "Jab EMA 9 EMA 21 ko upar cross kare aur RSI 50 se upar ho toh BUY karo, 15m timeframe par, SL 1.5% aur TP 3%"
  );
  const [stratName, setStratName] = useState("Hinglish EMA RSI Momentum");
  const [parsed, setParsed] = useState<any>(null);
  const [selectedPairs, setSelectedPairs] = useState<string[]>(["BTC-USD", "ETH-USD"]);
  const [pairsMode, setPairsMode] = useState<"SPECIFIC" | "ALL_COMPATIBLE">("SPECIFIC");

  // Backtesting State
  const [btStrategyId, setBtStrategyId] = useState<string>("");
  const [btSymbols, setBtSymbols] = useState<string[]>(["BTC-USD"]);
  const [btTimeframe, setBtTimeframe] = useState("15m");
  const [btLookback, setBtLookback] = useState("365");
  const [btCapital, setBtCapital] = useState("100000");
  const [btRisk, setBtRisk] = useState("1.0");
  const [btLeverage, setBtLeverage] = useState("1");
  const [btSpread, setBtSpread] = useState("2.0");
  const [btComm, setBtComm] = useState("5.0");
  const [btSlip, setBtSlip] = useState("1.5");
  const [btResult, setBtResult] = useState<any>(null);

  // Bot Editor / Assistant / Versions State
  const [editingBot, setEditingBot] = useState<any>(null);
  const [assistantBot, setAssistantBot] = useState<any>(null);
  const [assistantQ, setAssistantQ] = useState("");
  const [assistantResp, setAssistantResp] = useState<any>(null);
  const [versionsModal, setVersionsModal] = useState<{ strategy: any; versions: any[] } | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [dash, b, s, pb, sig, cp] = await Promise.all([
        api.getApexPilotDashboard(activeAccount.id),
        api.getBots(),
        api.getStrategies(),
        api.getPrebuiltStrategies(),
        api.getBotSignals(),
        api.getPairsCompatibility("15m"),
      ]);
      setDashboard(dash);
      setBots(b);
      setStrategies(s);
      setPrebuilt(pb);
      setSignals(sig);
      setCompatPairs(cp);
      if (!btStrategyId && s.length > 0) setBtStrategyId(s[0].id);
    } catch {
      // ignore transient
    }
  }, [activeAccount.id, btStrategyId]);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, 8000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const handleParse = async () => {
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.parseStrategyPrompt({ prompt, strategy_name: stratName });
      setParsed(res);
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message || "Failed to parse strategy" });
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmStrategyAndBot = async () => {
    if (!parsed) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.createStrategy({
        name: parsed.name || stratName,
        description: `Created via ApexPilot AI Builder`,
        source_prompt: prompt,
        config: parsed.config,
        explanation_en: parsed.explanation_en,
        explanation_hi: parsed.explanation_hi,
        auto_create_bot: true,
        account_id: activeAccount.id,
        symbols: selectedPairs,
        pairs_mode: pairsMode,
      });
      setBanner({
        type: "ok",
        msg: `Strategy '${res.strategy.name}' (DNA ${res.strategy.dna_hash}) saved & Bot '${res.bot?.name}' created!`,
      });
      setBtStrategyId(res.strategy.id);
      api.trackBetaEvent("first_strategy_created", { name: res.strategy.name });
      if (res.bot) api.trackBetaEvent("first_bot_created", { name: res.bot.name });
      await loadAll();
      setTab("bots");
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message || "Failed to create strategy/bot" });
    } finally {
      setBusy(false);
    }
  };

  const handleUsePrebuilt = async (pb: any, goBacktest = false) => {
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.createStrategy({
        name: pb.name,
        description: pb.description,
        config: pb.config,
        explanation_en: `${pb.name}: ${pb.description}`,
        explanation_hi: `${pb.name}: ${pb.description}`,
        is_prebuilt_clone: true,
        auto_create_bot: true,
        account_id: activeAccount.id,
        symbols: ["BTC-USD", "ETH-USD"],
      });
      setBtStrategyId(res.strategy.id);
      api.trackBetaEvent("first_strategy_created", { name: res.strategy.name });
      if (res.bot) api.trackBetaEvent("first_bot_created", { name: res.bot.name });
      const tf = pb.config?.timeframe || "15m";
      setBtTimeframe(tf);
      if (goBacktest) {
        setTab("backtest");
        const bt = await api.runBacktest({
          strategy_id: res.strategy.id,
          symbols: btSymbols,
          timeframe: tf,
          initial_capital: Number(btCapital) || 100000,
          risk_per_trade_pct: Number(btRisk) || 1.0,
          leverage: Number(btLeverage) || 1.0,
          spread_bps: Number(btSpread) || 2.0,
          commission_bps: Number(btComm) || 5.0,
          slippage_bps: Number(btSlip) || 1.5,
          lookback_days: Number(btLookback) || 365,
        });
        setBtResult(bt);
        setBanner({
          type: "ok",
          msg: `Ran ${btLookback}-day backtest for '${pb.name}': ${bt.metrics.total_trades} trades (${bt.metrics.win_rate}% win rate).`,
        });
      } else {
        if (res.bot?.id) {
          await api.botAction(res.bot.id, "enable").catch(() => {});
          await api.scanBot(res.bot.id).catch(() => {});
        }
        setBanner({
          type: "ok",
          msg: `Bot '${res.bot?.name}' created & activated — scanning live bars!`,
        });
        setTab("bots");
      }
      await loadAll();
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message || "Failed to clone prebuilt strategy" });
    } finally {
      setBusy(false);
    }
  };

  const handleScanBot = async (botId: string) => {
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.scanBot(botId);
      setBanner({
        type: "ok",
        msg: `Live Scan Complete (${res.signals_created} new signal${res.signals_created === 1 ? "" : "s"}): ${res.scan_summary}`,
      });
      await loadAll();
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message || "Bot scan failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleBotAction = async (botId: string, action: string) => {
    setBusy(true);
    setBanner(null);
    try {
      await api.botAction(botId, action);
      if (action === "enable" || action === "resume") {
        api.trackBetaEvent("first_bot_activated", { bot_id: botId });
      }
      await loadAll();
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message || `Action ${action} failed` });
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteBot = async (botId: string) => {
    setBusy(true);
    try {
      await api.deleteBot(botId);
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleEmergencyStop = async () => {
    setBusy(true);
    try {
      const res = await api.emergencyStopAll();
      setBanner({ type: "ok", msg: `Emergency Stop executed: ${res.stopped_count} active bot(s) stopped.` });
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleRunBacktest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!btStrategyId) {
      setBanner({ type: "err", msg: "Select or create a strategy first." });
      return;
    }
    setBusy(true);
    setBanner(null);
    try {
      const res = await api.runBacktest({
        strategy_id: btStrategyId,
        symbols: btSymbols,
        timeframe: btTimeframe,
        initial_capital: Number(btCapital) || 100000,
        risk_per_trade_pct: Number(btRisk) || 1.0,
        leverage: Number(btLeverage) || 1.0,
        spread_bps: Number(btSpread) || 2.0,
        commission_bps: Number(btComm) || 5.0,
        slippage_bps: Number(btSlip) || 1.5,
        lookback_days: Number(btLookback) || 365,
      });
      setBtResult(res);
      api.trackBetaEvent("first_backtest_completed", { timeframe: btTimeframe });
    } catch (e: any) {
      setBanner({ type: "err", msg: e.message || "Backtest failed" });
    } finally {
      setBusy(false);
    }
  };

  const handleAskAssistant = async (qText?: string) => {
    if (!assistantBot) return;
    const query = qText || assistantQ;
    if (!query.trim()) return;
    setBusy(true);
    try {
      const res = await api.askBotAssistant(assistantBot.id, query);
      setAssistantResp(res);
    } finally {
      setBusy(false);
    }
  };

  const handleApproveModification = async (patch: Record<string, any>) => {
    if (!assistantBot) return;
    const strat = strategies.find((s) => s.id === assistantBot.strategy_id);
    if (!strat) return;
    setBusy(true);
    try {
      const updated = await api.updateStrategy(strat.id, {
        config: { ...strat.config, ...patch },
        change_note: "Approved AI Assistant SL/TP suggestion",
      });
      setBanner({
        type: "ok",
        msg: `Saved new strategy version v${updated.version} (DNA ${updated.dna_hash}).`,
      });
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const openVersions = async (strategyId: string) => {
    const strat = strategies.find((s) => s.id === strategyId);
    if (!strat) return;
    const versions = await api.getStrategyVersions(strategyId);
    setVersionsModal({ strategy: strat, versions });
  };

  return (
    <div className="h-full flex flex-col bg-terminal-bg overflow-y-auto p-3 space-y-3">
      {/* Top KPI Summary + Emergency Stop */}
      <div className="flex flex-wrap items-center justify-between gap-2 bg-terminal-panel border border-terminal-border rounded-lg p-3">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-terminal-accent/20 border border-terminal-accent/40 flex items-center justify-center">
            <Bot className="w-4 h-4 text-terminal-accent" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-white">ApexPilot AI</h2>
            <p className="text-[11px] text-terminal-muted">
              Strategy Builder · Backtesting · Automated Paper Bots
            </p>
          </div>
        </div>

        {dashboard && (
          <div className="flex flex-wrap items-center gap-4 text-xs font-mono">
            <div>
              <span className="text-terminal-muted mr-1">Active Bots:</span>
              <b className="text-terminal-bull">{dashboard.active_bots}/{dashboard.total_bots}</b>
            </div>
            <div>
              <span className="text-terminal-muted mr-1">Today P&amp;L:</span>
              <b className={dashboard.today_bot_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                {dashboard.today_bot_pnl >= 0 ? "+" : ""}${dashboard.today_bot_pnl}
              </b>
            </div>
            <div>
              <span className="text-terminal-muted mr-1">Total P&amp;L:</span>
              <b className={dashboard.total_bot_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                {dashboard.total_bot_pnl >= 0 ? "+" : ""}${dashboard.total_bot_pnl}
              </b>
            </div>
            <div>
              <span className="text-terminal-muted mr-1">Signals:</span>
              <b className="text-white">{dashboard.total_signals}</b>
            </div>
            <div>
              <span className="text-terminal-muted mr-1">Win Rate:</span>
              <b className="text-terminal-accent">{dashboard.win_rate}%</b>
            </div>
            <div>
              <span className="text-terminal-muted mr-1">Open Pos:</span>
              <b className="text-white">{dashboard.open_positions}</b>
            </div>
          </div>
        )}

        <button
          onClick={handleEmergencyStop}
          disabled={busy}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-red-600/20 hover:bg-red-600/40 border border-red-500/50 text-red-300 text-xs font-bold transition"
        >
          <ShieldAlert className="w-3.5 h-3.5" /> Emergency Stop All Bots
        </button>
      </div>

      {/* Sub-Navigation */}
      <div className="flex flex-wrap items-center gap-1 bg-terminal-panel border border-terminal-border rounded-lg p-1.5">
        {(
          [
            { id: "bots", label: "My Bots", icon: Bot },
            { id: "builder", label: "Strategy Builder", icon: Sparkles },
            { id: "prebuilt", label: "Pre-Built Strategies (15)", icon: BookMarked },
            { id: "backtest", label: "Backtesting Lab", icon: FlaskConical },
            { id: "signals", label: "Live Signals", icon: Radio },
            { id: "performance", label: "Bot Performance", icon: BarChart3 },
          ] as const
        ).map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              onClick={() => setTab(item.id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition ${
                tab === item.id
                  ? "bg-terminal-accent text-white"
                  : "text-terminal-muted hover:text-white hover:bg-terminal-hover"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      {banner && (
        <div
          className={`px-3 py-2 rounded-lg border text-xs flex items-center justify-between ${
            banner.type === "ok"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
              : "bg-red-500/10 border-red-500/30 text-red-300"
          }`}
        >
          <span>{banner.msg}</span>
          <button onClick={() => setBanner(null)} className="text-[11px] underline ml-3">
            Dismiss
          </button>
        </div>
      )}

      {/* === TAB 1: MY BOTS === */}
      {tab === "bots" && (
        <div className="grid lg:grid-cols-12 gap-3">
          <div className={`${assistantBot || editingBot ? "lg:col-span-7" : "lg:col-span-12"} space-y-2.5`}>
            {bots.length === 0 ? (
              <div className="bg-terminal-panel border border-terminal-border rounded-lg p-8 text-center text-xs text-terminal-muted">
                No trading bots yet. Use <strong>Strategy Builder</strong> or{" "}
                <strong>Pre-Built Strategies</strong> to create your first bot.
              </div>
            ) : (
              bots.map((b) => (
                <div
                  key={b.id}
                  className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 space-y-2.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-sm text-white">{b.name}</span>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                          b.status === "ACTIVE"
                            ? "bg-emerald-500/20 text-terminal-bull"
                            : b.status === "HALTED"
                            ? "bg-red-500/20 text-terminal-bear"
                            : "bg-amber-500/15 text-amber-400"
                        }`}
                      >
                        {b.status}
                      </span>
                      <span className="text-[11px] font-mono text-terminal-muted">
                        {b.timeframe} · {b.pairs_mode === "ALL_COMPATIBLE" ? "All Compatible Pairs" : b.symbols.join(", ")}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1">
                      {b.status !== "ACTIVE" ? (
                        <button
                          onClick={() => handleBotAction(b.id, b.status === "PAUSED" ? "resume" : "enable")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-terminal-bull/20 text-terminal-bull hover:bg-terminal-bull/30 font-semibold"
                        >
                          <Play className="w-3 h-3" /> {b.status === "PAUSED" ? "Resume" : "Enable"}
                        </button>
                      ) : (
                        <button
                          onClick={() => handleBotAction(b.id, "pause")}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-amber-500/20 text-amber-300 hover:bg-amber-500/30 font-semibold"
                        >
                          <Pause className="w-3 h-3" /> Pause
                        </button>
                      )}
                      <button
                        onClick={() => handleScanBot(b.id)}
                        disabled={busy}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-terminal-accent/20 text-terminal-accent hover:bg-terminal-accent/30 font-semibold"
                        title="Scan live market bars right now"
                      >
                        <Radio className="w-3 h-3" /> Scan Now
                      </button>
                      <button
                        onClick={() => handleBotAction(b.id, "stop")}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
                      >
                        <Square className="w-3 h-3" /> Stop
                      </button>
                      <button
                        onClick={() => setEditingBot(b)}
                        className="px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-terminal-text hover:border-terminal-accent"
                      >
                        Edit Risk/Pairs
                      </button>
                      <button
                        onClick={() => openVersions(b.strategy_id)}
                        className="p-1.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
                        title="Strategy DNA & Versions"
                      >
                        <History className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => {
                          setAssistantBot(b);
                          setAssistantResp(null);
                        }}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-terminal-accent/20 text-terminal-accent hover:bg-terminal-accent/30 font-semibold"
                      >
                        <MessageSquare className="w-3 h-3" /> AI Assistant
                      </button>
                      <button
                        onClick={() => handleBotAction(b.id, "duplicate")}
                        className="p-1.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
                        title="Duplicate Bot"
                      >
                        <Copy className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() => handleDeleteBot(b.id)}
                        className="p-1.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-terminal-bear"
                        title="Delete Bot"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  {b.halt_reason && (
                    <div className="text-[11px] text-red-400 bg-red-500/10 border border-red-500/30 px-2.5 py-1 rounded">
                      Halt Reason: {b.halt_reason}
                    </div>
                  )}

                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-[11px] font-mono bg-terminal-bg p-2 rounded border border-terminal-border/60">
                    <div>Strategy: <b className="text-white">{b.strategy_name || "Custom"} v{b.strategy_version}</b></div>
                    <div>Signals: <b className="text-white">{b.stats?.signals_count ?? 0}</b></div>
                    <div>Trades: <b className="text-white">{b.stats?.trades_count ?? 0}</b></div>
                    <div>Max DD: <b className="text-white">{b.risk_config?.max_drawdown_pct}%</b></div>
                    <div>Risk/Trade: <b className="text-terminal-accent">{b.risk_config?.risk_per_trade_pct}%</b></div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-terminal-muted bg-terminal-bg/60 px-2.5 py-1.5 rounded border border-terminal-border/40">
                    <span>
                      Scanner: <b className="text-terminal-text">{b.stats?.last_scan_summary || "Click Resume or Scan Now to start scanning"}</b>
                    </span>
                    {b.stats?.last_scan_at && (
                      <span>{new Date(b.stats.last_scan_at).toLocaleTimeString()}</span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Inline Bot Risk & Pairs Editor OR AI Assistant */}
          {(editingBot || assistantBot) && (
            <div className="lg:col-span-5 space-y-3">
              {editingBot && (
                <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 space-y-3 text-xs">
                  <div className="flex items-center justify-between border-b border-terminal-border pb-2">
                    <span className="font-bold text-white">Edit Bot: {editingBot.name}</span>
                    <button onClick={() => setEditingBot(null)} className="text-terminal-muted hover:text-white">
                      Close
                    </button>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {[
                      { k: "risk_per_trade_pct", label: "Risk/Trade (%)" },
                      { k: "max_daily_loss_pct", label: "Max Daily Loss (%)" },
                      { k: "max_drawdown_pct", label: "Max Drawdown (%)" },
                      { k: "max_open_positions", label: "Max Open Positions" },
                      { k: "max_daily_trades", label: "Max Daily Trades" },
                      { k: "max_simultaneous_pairs", label: "Max Simult. Pairs" },
                      { k: "max_spread_bps", label: "Max Spread (bps)" },
                      { k: "max_leverage", label: "Max Leverage" },
                      { k: "max_correlated_positions", label: "Max Correlated Pos" },
                      { k: "cooldown_after_losses", label: "Cooldown After Losses" },
                    ].map((f) => (
                      <div key={f.k}>
                        <label className="block text-[10px] text-terminal-muted mb-0.5">{f.label}</label>
                        <input
                          type="number"
                          step="any"
                          value={editingBot.risk_config[f.k] ?? ""}
                          onChange={(e) =>
                            setEditingBot({
                              ...editingBot,
                              risk_config: {
                                ...editingBot.risk_config,
                                [f.k]: Number(e.target.value),
                              },
                            })
                          }
                          className="w-full px-2 py-1 rounded bg-terminal-bg border border-terminal-border font-mono text-white"
                        />
                      </div>
                    ))}
                  </div>
                  <div>
                    <label className="block text-[10px] text-terminal-muted mb-1">Pairs Mode</label>
                    <select
                      value={editingBot.pairs_mode}
                      onChange={(e) => setEditingBot({ ...editingBot, pairs_mode: e.target.value })}
                      className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                    >
                      <option value="SPECIFIC">Select Specific Pairs</option>
                      <option value="ALL_COMPATIBLE">All Compatible Pairs</option>
                    </select>
                  </div>
                  <button
                    onClick={async () => {
                      await api.updateBot(editingBot.id, {
                        pairs_mode: editingBot.pairs_mode,
                        risk_config: editingBot.risk_config,
                      });
                      setEditingBot(null);
                      loadAll();
                    }}
                    className="w-full py-2 rounded bg-terminal-accent text-white font-semibold"
                  >
                    Save Bot Configuration
                  </button>
                </div>
              )}

              {assistantBot && (
                <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 space-y-3 text-xs">
                  <div className="flex items-center justify-between border-b border-terminal-border pb-2">
                    <span className="font-bold text-white flex items-center gap-1.5">
                      <MessageSquare className="w-3.5 h-3.5 text-terminal-accent" />
                      AI Assistant — {assistantBot.name}
                    </span>
                    <button onClick={() => setAssistantBot(null)} className="text-terminal-muted hover:text-white">
                      Close
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {[
                      "Why did my bot enter this trade?",
                      "Why did it skip a trade?",
                      "Explain my strategy in Hindi",
                      "Which pairs perform best?",
                      "Explain my last 10 trades",
                      "Is my strategy overfitted?",
                      "Why is my strategy losing?",
                    ].map((q) => (
                      <button
                        key={q}
                        onClick={() => {
                          setAssistantQ(q);
                          handleAskAssistant(q);
                        }}
                        className="px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-[10px] text-terminal-muted hover:text-white"
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                  <div className="flex gap-1.5">
                    <input
                      type="text"
                      value={assistantQ}
                      onChange={(e) => setAssistantQ(e.target.value)}
                      placeholder="Ask about your bot..."
                      className="flex-1 px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                    />
                    <button
                      onClick={() => handleAskAssistant()}
                      disabled={busy}
                      className="px-3 py-1.5 rounded bg-terminal-accent text-white font-semibold inline-flex items-center gap-1"
                    >
                      <Send className="w-3 h-3" /> Ask
                    </button>
                  </div>
                  {assistantResp && (
                    <div className="bg-terminal-bg border border-terminal-border rounded p-2.5 space-y-2">
                      <p className="text-terminal-text leading-relaxed">{assistantResp.answer}</p>
                      {assistantResp.suggested_modification && (
                        <div className="pt-2 border-t border-terminal-border flex items-center justify-between gap-2">
                          <span className="text-[11px] text-amber-300">
                            {assistantResp.suggested_modification.note}
                          </span>
                          <button
                            onClick={() =>
                              handleApproveModification(assistantResp.suggested_modification.config_patch)
                            }
                            className="px-2.5 py-1 rounded bg-terminal-bull text-white text-[11px] font-semibold shrink-0"
                          >
                            Approve &amp; Save New Version
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* === TAB 2: AI STRATEGY BUILDER === */}
      {tab === "builder" && (
        <div className="grid lg:grid-cols-12 gap-3 text-xs">
          <div className="lg:col-span-6 bg-terminal-panel border border-terminal-border rounded-lg p-4 space-y-3">
            <h3 className="text-sm font-bold text-white">Describe Your Strategy (English or Hinglish)</h3>
            <div>
              <label className="block text-terminal-muted mb-1">Strategy Name</label>
              <input
                type="text"
                value={stratName}
                onChange={(e) => setStratName(e.target.value)}
                className="w-full px-3 py-2 rounded bg-terminal-bg border border-terminal-border text-white"
              />
            </div>
            <div>
              <label className="block text-terminal-muted mb-1">Strategy Prompt</label>
              <textarea
                rows={4}
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="e.g., Jab EMA 9 EMA 21 ko upar cross kare aur RSI 50 se upar ho toh buy karo, SL 1.5% TP 3% on 15m"
                className="w-full px-3 py-2 rounded bg-terminal-bg border border-terminal-border text-white"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-terminal-muted mb-1">Pairs Mode</label>
                <select
                  value={pairsMode}
                  onChange={(e) => setPairsMode(e.target.value as any)}
                  className="w-full px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                >
                  <option value="SPECIFIC">Select Specific Pairs</option>
                  <option value="ALL_COMPATIBLE">All Compatible Pairs</option>
                </select>
              </div>
              <div>
                <label className="block text-terminal-muted mb-1">Selected Pairs ({selectedPairs.length})</label>
                <div className="max-h-24 overflow-y-auto bg-terminal-bg border border-terminal-border rounded p-1.5 space-y-1">
                  {compatPairs.map((cp) => (
                    <label key={cp.symbol} className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="flex items-center gap-1.5">
                        <input
                          type="checkbox"
                          disabled={!cp.compatible}
                          checked={selectedPairs.includes(cp.symbol)}
                          onChange={(e) =>
                            setSelectedPairs((prev) =>
                              e.target.checked ? [...prev, cp.symbol] : prev.filter((x) => x !== cp.symbol)
                            )
                          }
                        />
                        <span className={cp.compatible ? "text-white" : "text-terminal-muted line-through"}>
                          {cp.symbol}
                        </span>
                      </span>
                      <span className="text-[9px] text-terminal-muted">{cp.feed_status}</span>
                    </label>
                  ))}
                </div>
              </div>
            </div>
            <button
              onClick={handleParse}
              disabled={busy}
              className="w-full py-2.5 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white font-semibold inline-flex items-center justify-center gap-2"
            >
              <Sparkles className="w-4 h-4" /> Understand, Validate &amp; Explain Strategy
            </button>
          </div>

          <div className="lg:col-span-6 bg-terminal-panel border border-terminal-border rounded-lg p-4 space-y-3">
            <h3 className="text-sm font-bold text-white">AI Strategy Analysis &amp; Executable Config</h3>
            {!parsed ? (
              <div className="text-terminal-muted py-12 text-center">
                Click <strong>Understand, Validate &amp; Explain Strategy</strong> to inspect logic, DNA fingerprint, and create your bot.
              </div>
            ) : (
              <div className="space-y-3">
                {parsed.clarifying_questions?.length > 0 && (
                  <div className="p-2.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-300 space-y-1">
                    <div className="font-semibold flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5" /> Clarifications / Defaults Applied:
                    </div>
                    {parsed.clarifying_questions.map((q: string, idx: number) => (
                      <div key={idx}>• {q}</div>
                    ))}
                  </div>
                )}
                <div className="p-2.5 rounded bg-terminal-bg border border-terminal-border space-y-1.5">
                  <div className="text-[10px] uppercase text-terminal-accent font-semibold">English Explanation</div>
                  <p>{parsed.explanation_en}</p>
                  <div className="text-[10px] uppercase text-terminal-bull font-semibold pt-1">Hinglish / Hindi Explanation</div>
                  <p>{parsed.explanation_hi}</p>
                </div>
                <div className="p-2.5 rounded bg-terminal-bg border border-terminal-border font-mono text-[11px] overflow-x-auto">
                  <div className="text-terminal-muted mb-1">
                    Strategy DNA: <b className="text-white">{parsed.dna_hash}</b>
                  </div>
                  <pre>{JSON.stringify(parsed.config, null, 2)}</pre>
                </div>
                <button
                  onClick={handleConfirmStrategyAndBot}
                  disabled={busy}
                  className="w-full py-2.5 rounded-lg bg-terminal-bull hover:bg-emerald-600 text-white font-bold inline-flex items-center justify-center gap-2"
                >
                  <CheckCircle2 className="w-4 h-4" /> Confirm Strategy &amp; Auto-Create Trading Bot
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* === TAB 3: PRE-BUILT STRATEGIES (15) === */}
      {tab === "prebuilt" && (
        <div className="grid md:grid-cols-3 gap-3 text-xs">
          {prebuilt.map((pb) => (
            <div
              key={pb.id}
              className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 flex flex-col justify-between space-y-3"
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="font-bold text-white text-sm">{pb.name}</span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-terminal-bg border border-terminal-border text-terminal-accent">
                    {pb.category}
                  </span>
                </div>
                <p className="text-terminal-muted text-[11px] mb-2">{pb.description}</p>
                <div className="text-[11px] font-mono text-terminal-text bg-terminal-bg p-2 rounded border border-terminal-border/60">
                  TF: {pb.config.timeframe} · SL: {pb.config.sl_pct}% · TP: {pb.config.tp_pct}%
                </div>
              </div>
              <div className="flex gap-2">
                <button
                  onClick={() => handleUsePrebuilt(pb, false)}
                  disabled={busy}
                  className="flex-1 py-1.5 rounded bg-terminal-accent text-white font-semibold"
                >
                  Create Bot
                </button>
                <button
                  onClick={() => handleUsePrebuilt(pb, true)}
                  disabled={busy}
                  className="flex-1 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white hover:border-terminal-accent"
                >
                  Backtest
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* === TAB 4: BACKTESTING LAB === */}
      {tab === "backtest" && (
        <div className="space-y-3 text-xs">
          <form
            onSubmit={handleRunBacktest}
            className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 grid grid-cols-2 md:grid-cols-5 gap-2.5 items-end"
          >
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Strategy</label>
              <select
                value={btStrategyId}
                onChange={(e) => setBtStrategyId(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
              >
                {strategies.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} (v{s.version})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Pair</label>
              <select
                value={btSymbols[0] || "BTC-USD"}
                onChange={(e) => setBtSymbols([e.target.value])}
                className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
              >
                {compatPairs.map((cp) => (
                  <option key={cp.symbol} value={cp.symbol}>
                    {cp.symbol} ({cp.feed_status})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Timeframe</label>
              <select
                value={btTimeframe}
                onChange={(e) => setBtTimeframe(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
              >
                {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                  <option key={tf} value={tf}>{tf}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Lookback</label>
              <select
                value={btLookback}
                onChange={(e) => setBtLookback(e.target.value)}
                className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
              >
                <option value="365">1 Year (365D)</option>
                <option value="180">6 Months (180D)</option>
                <option value="90">3 Months (90D)</option>
                <option value="30">30 Days</option>
              </select>
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Capital ($)</label>
              <input type="number" value={btCapital} onChange={(e) => setBtCapital(e.target.value)} className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Risk/Trade (%)</label>
              <input type="number" step="0.1" value={btRisk} onChange={(e) => setBtRisk(e.target.value)} className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Leverage</label>
              <input type="number" step="1" value={btLeverage} onChange={(e) => setBtLeverage(e.target.value)} className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Spread (bps)</label>
              <input type="number" step="0.5" value={btSpread} onChange={(e) => setBtSpread(e.target.value)} className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Commission (bps)</label>
              <input type="number" step="0.5" value={btComm} onChange={(e) => setBtComm(e.target.value)} className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white" />
            </div>
            <div>
              <label className="block text-[10px] text-terminal-muted mb-1">Slippage (bps)</label>
              <input type="number" step="0.5" value={btSlip} onChange={(e) => setBtSlip(e.target.value)} className="w-full px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white" />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="py-2 rounded bg-terminal-accent hover:bg-blue-600 text-white font-bold"
            >
              {busy ? "Running..." : "Run Backtest"}
            </button>
          </form>

          {btResult && (
            <div className="space-y-3">
              {/* Data Window Info Bar */}
              <div className="flex flex-wrap items-center justify-between gap-2 bg-terminal-panel border border-terminal-border rounded-lg px-3 py-2 text-[11px] font-mono">
                <span className="text-terminal-muted">
                  Coverage: <b className="text-white">{btResult.actual_days_covered ?? btResult.lookback_days ?? btLookback} Days</b>
                  {btResult.date_start && btResult.date_end ? ` (${btResult.date_start} → ${btResult.date_end})` : ""} · Bars:{" "}
                  <b className="text-terminal-accent">{btResult.bars_analyzed ?? "—"}</b>
                </span>
                <span className="px-2 py-0.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted">
                  Feed: {btResult.data_source || "REAL_HISTORICAL"}
                </span>
              </div>

              {/* Metrics + Robustness */}
              <div className="grid grid-cols-2 md:grid-cols-5 gap-2.5">
                {[
                  { label: "Total Trades", v: btResult.metrics.total_trades },
                  { label: "Win Rate", v: `${btResult.metrics.win_rate}%` },
                  { label: "Net P&L", v: `$${btResult.metrics.net_pnl}` },
                  { label: "Return %", v: `${btResult.metrics.return_pct}%` },
                  { label: "Profit Factor", v: btResult.metrics.profit_factor },
                  { label: "Expectancy", v: `$${btResult.metrics.expectancy}` },
                  { label: "Max Drawdown", v: `${btResult.metrics.max_drawdown_pct}%` },
                  { label: "Avg R:R", v: `${btResult.metrics.avg_rr}R` },
                  { label: "Sharpe Ratio", v: btResult.metrics.sharpe_ratio },
                  {
                    label: "Robustness Score",
                    v: `${btResult.robustness.score}/100 (${btResult.robustness.grade})`,
                  },
                ].map((c) => (
                  <div key={c.label} className="bg-terminal-panel border border-terminal-border rounded-lg p-3">
                    <div className="text-[10px] text-terminal-muted">{c.label}</div>
                    <div className="text-sm font-bold font-mono text-white">{c.v}</div>
                  </div>
                ))}
              </div>

              {/* Robustness Warnings & Walk-Forward / OOS */}
              <div className="grid md:grid-cols-2 gap-3">
                <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3 space-y-2">
                  <div className="font-bold text-white">Robustness &amp; Overfitting Analysis</div>
                  {btResult.robustness.strengths.map((s: string, i: number) => (
                    <div key={i} className="text-terminal-bull">✓ {s}</div>
                  ))}
                  {btResult.robustness.weaknesses.map((w: string, i: number) => (
                    <div key={i} className="text-terminal-bear">✗ {w}</div>
                  ))}
                  {btResult.robustness.warnings.map((w: string, i: number) => (
                    <div key={i} className="text-amber-300 text-[11px]">⚠ {w}</div>
                  ))}
                </div>
                <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3 space-y-2">
                  <div className="font-bold text-white">Out-of-Sample (30%) &amp; Walk-Forward Folds</div>
                  <div className="font-mono text-[11px] bg-terminal-bg p-2 rounded border border-terminal-border/60">
                    OOS Trades: {btResult.metrics.out_of_sample?.total_trades} · OOS Net P&amp;L: $
                    {btResult.metrics.out_of_sample?.net_pnl} · OOS WR:{" "}
                    {btResult.metrics.out_of_sample?.win_rate}%
                  </div>
                  <div className="space-y-1 max-h-28 overflow-y-auto font-mono text-[11px]">
                    {btResult.metrics.walk_forward?.map((w: any, idx: number) => (
                      <div key={idx} className="flex justify-between border-b border-terminal-border/40 py-0.5">
                        <span>{w.symbol} Fold {w.fold} (SL {w.selected_sl}/TP {w.selected_tp})</span>
                        <span>IS: {w.in_sample_return_pct}% | OOS: {w.out_of_sample_return_pct}%</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>

              {/* Equity Curve & Monthly Returns */}
              <div className="grid md:grid-cols-12 gap-3">
                <div className="md:col-span-7 bg-terminal-panel border border-terminal-border rounded-lg p-3 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-white">1-Year Equity Curve</span>
                    <span
                      className={`font-mono font-bold ${
                        btResult.metrics.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {btResult.metrics.net_pnl >= 0 ? "+" : "-"}${Math.abs(btResult.metrics.net_pnl).toFixed(2)} (
                      {btResult.metrics.return_pct}%)
                    </span>
                  </div>
                  {btResult.equity_curve && btResult.equity_curve.length >= 2 ? (
                    (() => {
                      const pts = btResult.equity_curve as { time: number; equity: number }[];
                      const minEq = Math.min(...pts.map((p) => p.equity));
                      const maxEq = Math.max(...pts.map((p) => p.equity));
                      const span = Math.max(1, maxEq - minEq);
                      const w = 600;
                      const h = 140;
                      const poly = pts
                        .map((p, idx) => {
                          const x = (idx / (pts.length - 1)) * w;
                          const y = h - 10 - ((p.equity - minEq) / span) * (h - 20);
                          return `${x.toFixed(1)},${y.toFixed(1)}`;
                        })
                        .join(" ");
                      const isUp = pts[pts.length - 1].equity >= pts[0].equity;
                      return (
                        <div>
                          <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-36 bg-terminal-bg rounded border border-terminal-border/60">
                            <polyline
                              fill="none"
                              stroke={isUp ? "#10B981" : "#EF4444"}
                              strokeWidth="2.2"
                              points={poly}
                            />
                          </svg>
                          <div className="flex justify-between text-[10px] font-mono text-terminal-muted mt-1">
                            <span>Low: ${minEq.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                            <span>Start: ${pts[0].equity.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                            <span>End: ${pts[pts.length - 1].equity.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                            <span>High: ${maxEq.toLocaleString(undefined, { maximumFractionDigits: 0 })}</span>
                          </div>
                        </div>
                      );
                    })()
                  ) : (
                    <div className="text-terminal-muted py-8 text-center">No equity curve points.</div>
                  )}
                </div>

                <div className="md:col-span-5 bg-terminal-panel border border-terminal-border rounded-lg p-3 space-y-2">
                  <div className="font-bold text-white">Monthly Returns</div>
                  {btResult.metrics.monthly_returns?.length > 0 ? (
                    <div className="grid grid-cols-3 gap-1.5 max-h-44 overflow-y-auto">
                      {btResult.metrics.monthly_returns.map((m: any) => (
                        <div
                          key={m.month}
                          className={`p-2 rounded border font-mono text-[10px] ${
                            m.net_pnl >= 0
                              ? "bg-emerald-500/10 border-emerald-500/30 text-terminal-bull"
                              : "bg-red-500/10 border-red-500/30 text-terminal-bear"
                          }`}
                        >
                          <div className="text-terminal-muted">{m.month}</div>
                          <div className="font-bold">
                            {m.net_pnl >= 0 ? "+" : "-"}${Math.abs(m.net_pnl).toFixed(0)}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="text-terminal-muted py-8 text-center">No monthly trade data.</div>
                  )}
                </div>
              </div>

              {/* Backtest Trade-by-Trade History */}
              <div className="bg-terminal-panel border border-terminal-border rounded-lg overflow-hidden">
                <div className="px-3 py-2 border-b border-terminal-border flex items-center justify-between">
                  <span className="font-bold text-white">
                    Simulated Trade History ({btResult.trades?.length || 0} Trades)
                  </span>
                  <span className="text-[10px] text-terminal-muted font-mono">
                    Showing latest {Math.min(100, btResult.trades?.length || 0)} trades
                  </span>
                </div>
                <div className="md:hidden divide-y divide-terminal-border/40 max-h-80 overflow-y-auto">
                  {(btResult.trades || []).length === 0 ? (
                    <div className="text-center py-6 text-terminal-muted">
                      No trades triggered in this window. Try a shorter timeframe or different strategy.
                    </div>
                  ) : (
                    [...(btResult.trades || [])].reverse().slice(0, 100).map((t: any, idx: number) => (
                      <div key={idx} className="p-2.5 space-y-1 font-mono text-[11px]">
                        <div className="flex items-center justify-between">
                          <div className="flex items-center gap-1.5">
                            <span className="font-bold text-white">{t.symbol}</span>
                            <span className={`font-bold ${t.side === "LONG" ? "text-terminal-bull" : "text-terminal-bear"}`}>{t.side}</span>
                            <span className="text-[10px] text-terminal-muted">{t.close_reason}</span>
                          </div>
                          <span className={`font-bold ${t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}`}>
                            {t.net_pnl >= 0 ? "+" : "-"}${Math.abs(t.net_pnl).toFixed(2)} ({t.r_multiple}R)
                          </span>
                        </div>
                        <div className="flex justify-between text-[10px] text-terminal-muted">
                          <span>{new Date((t.exit_time || t.entry_time) * 1000).toLocaleDateString()}</span>
                          <span>${Number(t.entry_price).toLocaleString()} → ${Number(t.exit_price).toLocaleString()}</span>
                        </div>
                      </div>
                    ))
                  )}
                </div>
                <div className="hidden md:block overflow-x-auto max-h-80">
                  <table className="w-full text-[11px]">
                    <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60 sticky top-0">
                      <tr>
                        <th className="text-left px-3 py-2">Date</th>
                        <th className="text-left px-2 py-2">Symbol</th>
                        <th className="text-left px-2 py-2">Side</th>
                        <th className="text-right px-2 py-2">Entry</th>
                        <th className="text-right px-2 py-2">Exit</th>
                        <th className="text-right px-2 py-2">Reason</th>
                        <th className="text-right px-2 py-2">R</th>
                        <th className="text-right px-3 py-2">Net P&amp;L</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border/40 font-mono">
                      {(btResult.trades || []).length === 0 ? (
                        <tr>
                          <td colSpan={8} className="text-center py-6 text-terminal-muted">
                            No trades triggered in this window. Try a shorter timeframe or different strategy.
                          </td>
                        </tr>
                      ) : (
                        [...(btResult.trades || [])].reverse().slice(0, 100).map((t: any, idx: number) => (
                          <tr key={idx} className="hover:bg-terminal-card/40">
                            <td className="px-3 py-1.5 text-terminal-muted whitespace-nowrap">
                              {new Date((t.exit_time || t.entry_time) * 1000).toLocaleDateString()}
                            </td>
                            <td className="px-2 py-1.5 font-semibold text-white">{t.symbol}</td>
                            <td
                              className={`px-2 py-1.5 font-bold ${
                                t.side === "LONG" ? "text-terminal-bull" : "text-terminal-bear"
                              }`}
                            >
                              {t.side}
                            </td>
                            <td className="px-2 py-1.5 text-right">${Number(t.entry_price).toLocaleString()}</td>
                            <td className="px-2 py-1.5 text-right">${Number(t.exit_price).toLocaleString()}</td>
                            <td className="px-2 py-1.5 text-right text-terminal-muted">{t.close_reason}</td>
                            <td className="px-2 py-1.5 text-right">{t.r_multiple}R</td>
                            <td
                              className={`px-3 py-1.5 text-right font-bold ${
                                t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                              }`}
                            >
                              {t.net_pnl >= 0 ? "+" : "-"}${Math.abs(t.net_pnl).toFixed(2)}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* === TAB 5: LIVE SIGNALS (EXPLAIN EVERY TRADE) === */}
      {tab === "signals" && (
        <div className="bg-terminal-panel border border-terminal-border rounded-lg overflow-hidden text-xs">
          <div className="p-3 border-b border-terminal-border font-bold text-white">
            Live Bot Signals &amp; Execution Explanations
          </div>
          <div className="divide-y divide-terminal-border/40 max-h-[520px] overflow-y-auto">
            {signals.length === 0 ? (
              <div className="p-8 text-center text-terminal-muted">
                No signals generated yet. Enable a bot to stream live signals.
              </div>
            ) : (
              signals.map((s) => (
                <div key={s.id} className="p-3 hover:bg-terminal-card/40 space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          s.side === "BUY" ? "bg-emerald-500/20 text-terminal-bull" : "bg-red-500/20 text-terminal-bear"
                        }`}
                      >
                        {s.side}
                      </span>
                      <button
                        onClick={() => onSelectSymbolAndOpenChart(s.symbol)}
                        className="font-bold text-white hover:text-terminal-accent"
                      >
                        {s.symbol}
                      </button>
                      <span className="text-terminal-muted">{s.bot_name} · {s.strategy_name} ({s.timeframe})</span>
                    </div>
                    <span
                      className={`font-mono text-[10px] px-2 py-0.5 rounded ${
                        s.action === "EXECUTED"
                          ? "bg-terminal-accent/20 text-terminal-accent"
                          : "bg-amber-500/20 text-amber-300"
                      }`}
                    >
                      {s.action} @ {s.price}
                    </span>
                  </div>
                  <div className="text-terminal-text">{s.reason_text}</div>
                  <div className="text-[10px] font-mono text-terminal-muted">
                    SL: {s.stop_loss ?? "—"} | TP: {s.take_profit ?? "—"} | R:R: {s.risk_reward ?? "—"}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* === TAB 6: BOT PERFORMANCE === */}
      {tab === "performance" && (
        <div className="bg-terminal-panel border border-terminal-border rounded-lg overflow-x-auto text-xs">
          <table className="w-full">
            <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60">
              <tr>
                <th className="text-left px-3 py-2">Bot</th>
                <th className="text-left px-2 py-2">Strategy</th>
                <th className="text-left px-2 py-2">Status</th>
                <th className="text-right px-2 py-2">Signals</th>
                <th className="text-right px-2 py-2">Trades</th>
                <th className="text-right px-3 py-2">Timeframe</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/40">
              {bots.map((b) => (
                <tr key={b.id}>
                  <td className="px-3 py-2 font-bold text-white">{b.name}</td>
                  <td className="px-2 py-2 text-terminal-muted">{b.strategy_name} v{b.strategy_version}</td>
                  <td className="px-2 py-2">{b.status}</td>
                  <td className="px-2 py-2 text-right font-mono">{b.stats?.signals_count ?? 0}</td>
                  <td className="px-2 py-2 text-right font-mono">{b.stats?.trades_count ?? 0}</td>
                  <td className="px-3 py-2 text-right font-mono">{b.timeframe}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Strategy DNA & Versions Modal */}
      {versionsModal && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="bg-terminal-panel border border-terminal-border rounded-xl max-w-xl w-full p-4 space-y-3 text-xs">
            <div className="flex items-center justify-between border-b border-terminal-border pb-2">
              <span className="font-bold text-white">
                Strategy DNA &amp; Version History — {versionsModal.strategy.name}
              </span>
              <button onClick={() => setVersionsModal(null)} className="text-terminal-muted hover:text-white">
                Close
              </button>
            </div>
            <div className="max-h-80 overflow-y-auto space-y-2">
              {versionsModal.versions.map((v) => (
                <div key={v.id} className="bg-terminal-bg border border-terminal-border rounded p-2.5 space-y-1">
                  <div className="flex justify-between font-mono">
                    <b className="text-white">v{v.version} · DNA {v.dna_hash}</b>
                    <span className="text-terminal-muted">{new Date(v.created_at).toLocaleString()}</span>
                  </div>
                  <div className="text-terminal-accent">{v.change_note}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
