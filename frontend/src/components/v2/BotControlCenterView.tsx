"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bot,
  Play,
  Pause,
  Square,
  ShieldAlert,
  Radio,
  Trash2,
  Plus,
  Pencil,
  Copy,
  Radar,
  X,
  AlertCircle,
  CheckCircle2,
} from "lucide-react";
import { api } from "@/lib/api";
import { TradingAccount } from "@/types/trading";
import { EmptyState, SectionHeader, StatTile, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";
import RiskDashboardView from "@/components/v2/RiskDashboardView";

interface Props {
  activeAccount: TradingAccount;
  isBeginner?: boolean;
  onSelectSymbolAndOpenChart: (symbol: string) => void;
}

const BOT_TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"] as const;
const DEFAULT_SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD", "NIFTY50", "GOLD-MCX", "EUR-USD"];

export default function BotControlCenterView({ activeAccount, isBeginner = false, onSelectSymbolAndOpenChart }: Props) {
  const [bots, setBots] = useState<any[]>([]);
  const [signals, setSignals] = useState<any[]>([]);
  const [strategies, setStrategies] = useState<any[]>([]);
  const [availableSymbols, setAvailableSymbols] = useState<string[]>(DEFAULT_SYMBOLS);
  const [selectedBotId, setSelectedBotId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [scanningId, setScanningId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create / Edit Bot Modal state
  const [formOpen, setFormOpen] = useState(false);
  const [editingBotId, setEditingBotId] = useState<string | null>(null);
  const [formName, setFormName] = useState("");
  const [formStrategyId, setFormStrategyId] = useState("");
  const [formTimeframe, setFormTimeframe] = useState<string>("15m");
  const [formPairsMode, setFormPairsMode] = useState<"SPECIFIC" | "ALL_COMPATIBLE">("SPECIFIC");
  const [formSymbols, setFormSymbols] = useState<string[]>(["BTC-USD"]);
  const [formRiskPct, setFormRiskPct] = useState("1.0");
  const [formMaxOpen, setFormMaxOpen] = useState("5");
  const [formMaxDaily, setFormMaxDaily] = useState("20");
  const [formMaxDd, setFormMaxDd] = useState("15.0");
  const [formMaxSpread, setFormMaxSpread] = useState("35");
  const [formCapAlloc, setFormCapAlloc] = useState("25000");
  const [formEnableNow, setFormEnableNow] = useState(true);
  const [inspectorTab, setInspectorTab] = useState<"signals" | "trades" | "risk">("signals");
  const [viewSection, setViewSection] = useState<"bots" | "risk">("bots");
  const [activity, setActivity] = useState<any>(null);

  const loadAll = useCallback(async () => {
    try {
      const [b, sig, strats, insts] = await Promise.all([
        api.getBots(),
        api.getBotSignals(),
        api.getStrategies().catch(() => []),
        api.getInstruments().catch(() => []),
      ]);
      const botList = b || [];
      setBots(botList);
      setSignals(sig || []);
      setStrategies(strats || []);
      if (insts && insts.length > 0) {
        setAvailableSymbols(insts.map((i: any) => i.symbol));
      }
      setSelectedBotId((prev) => {
        if (prev && botList.some((x: any) => x.id === prev)) return prev;
        return botList[0]?.id || null;
      });
    } catch {
      // ignore transient poll errors
    }
  }, []);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, 8000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const selectedBot = bots.find((b) => b.id === selectedBotId) || bots[0] || null;

  useEffect(() => {
    if (!selectedBot?.id) {
      setActivity(null);
      return;
    }
    api.getBotActivity(selectedBot.id).then(setActivity).catch(() => {});
  }, [selectedBot?.id, bots]);
  const activeCount = bots.filter((b) => b.status === "ACTIVE").length;
  const pausedCount = bots.filter((b) => b.status === "PAUSED").length;
  const haltedCount = bots.filter((b) => b.status === "HALTED" || b.status === "STOPPED").length;

  const openCreateModal = () => {
    setError(null);
    setEditingBotId(null);
    const firstStrat = strategies[0];
    setFormName(firstStrat ? `${firstStrat.name} Bot` : "ApexPilot Paper Bot");
    setFormStrategyId(firstStrat?.id || "");
    setFormTimeframe(firstStrat?.config?.timeframe || firstStrat?.dsl?.entry_timeframe || "15m");
    setFormPairsMode("SPECIFIC");
    setFormSymbols(["BTC-USD"]);
    setFormRiskPct("1.0");
    setFormMaxOpen("5");
    setFormMaxDaily("20");
    setFormMaxDd("15.0");
    setFormMaxSpread("35");
    setFormCapAlloc("25000");
    setFormEnableNow(firstStrat?.approval_status === "APPROVED");
    setFormOpen(true);
  };

  const openEditModal = (bot: any) => {
    setError(null);
    setEditingBotId(bot.id);
    setFormName(bot.name || "");
    setFormStrategyId(bot.strategy_id || strategies[0]?.id || "");
    setFormTimeframe(bot.timeframe || "15m");
    setFormPairsMode(bot.pairs_mode === "ALL_COMPATIBLE" ? "ALL_COMPATIBLE" : "SPECIFIC");
    setFormSymbols(bot.symbols && bot.symbols.length > 0 ? bot.symbols : ["BTC-USD"]);
    const rc = bot.risk_config || {};
    setFormRiskPct(String(rc.risk_per_trade_pct ?? 1.0));
    setFormMaxOpen(String(rc.max_open_positions ?? 5));
    setFormMaxDaily(String(rc.max_daily_trades ?? 20));
    setFormMaxDd(String(rc.max_drawdown_pct ?? 15.0));
    setFormMaxSpread(String(rc.max_spread_bps ?? 35));
    setFormCapAlloc(String(rc.capital_allocation ?? 25000));
    setFormOpen(true);
  };

  const toggleSymbol = (sym: string) => {
    setFormSymbols((prev) =>
      prev.includes(sym) ? (prev.length > 1 ? prev.filter((s) => s !== sym) : prev) : [...prev, sym]
    );
  };

  const handleSaveBot = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (!formName.trim() || formName.trim().length < 2) {
      setError("Bot name must be at least 2 characters.");
      return;
    }
    if (!formStrategyId) {
      setError("Please select a strategy first (create one in Strategy Lab if none exist).");
      return;
    }
    if (formPairsMode === "SPECIFIC" && formSymbols.length === 0) {
      setError("Select at least one trading pair.");
      return;
    }

    const risk_config = {
      capital_allocation: Math.max(100, Number(formCapAlloc) || 25000),
      risk_per_trade_pct: Math.max(0.1, Number(formRiskPct) || 1.0),
      max_open_positions: Math.max(1, Math.round(Number(formMaxOpen) || 5)),
      max_daily_trades: Math.max(1, Math.round(Number(formMaxDaily) || 20)),
      max_drawdown_pct: Math.max(1.0, Number(formMaxDd) || 15.0),
      max_spread_bps: Math.max(1.0, Number(formMaxSpread) || 35.0),
    };

    setBusy(true);
    try {
      if (editingBotId) {
        const updated = await api.updateBot(editingBotId, {
          name: formName.trim(),
          strategy_id: formStrategyId,
          timeframe: formTimeframe,
          pairs_mode: formPairsMode,
          symbols: formSymbols,
          risk_config,
        });
        setSelectedBotId(updated.id);
        setNotice(`Updated "${updated.name}" (${updated.timeframe}) successfully.`);
      } else {
        const created = await api.createBot({
          name: formName.trim(),
          account_id: activeAccount.id,
          strategy_id: formStrategyId,
          timeframe: formTimeframe,
          pairs_mode: formPairsMode,
          symbols: formSymbols,
          risk_config,
          enable_immediately: formEnableNow,
        });
        setSelectedBotId(created.id);
        setNotice(`Created bot "${created.name}" on ${created.timeframe} (${created.status}).`);
      }
      setFormOpen(false);
      await loadAll();
    } catch (err: any) {
      setError(err?.message || "Failed to save bot.");
    } finally {
      setBusy(false);
    }
  };

  const handleAction = async (botId: string, action: "enable" | "pause" | "stop" | "duplicate") => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.botAction(botId, action);
      if (action === "duplicate" && updated?.id) {
        setSelectedBotId(updated.id);
        setNotice(`Duplicated bot "${updated.name}".`);
      } else {
        setNotice(`Bot status updated to ${updated?.status || action.toUpperCase()}.`);
      }
      await loadAll();
    } catch (err: any) {
      setError(err?.message || `Failed to ${action} bot.`);
    } finally {
      setBusy(false);
    }
  };

  const handleQuickTimeframe = async (bot: any, newTf: string) => {
    if (newTf === bot.timeframe) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.updateBot(bot.id, { timeframe: newTf });
      setNotice(`Changed "${updated.name}" timeframe to ${updated.timeframe}.`);
      await loadAll();
    } catch (err: any) {
      setError(err?.message || "Failed to update timeframe.");
    } finally {
      setBusy(false);
    }
  };

  const handleScanNow = async (bot: any) => {
    setScanningId(bot.id);
    setError(null);
    setNotice(null);
    try {
      const res = await api.scanBot(bot.id);
      setNotice(`Scan complete (${bot.timeframe}): ${res.scan_summary} · ${res.signals_created} signal(s)`);
      await loadAll();
    } catch (err: any) {
      setError(err?.message || "Bot scan failed.");
    } finally {
      setScanningId(null);
    }
  };

  const handleDeleteBot = async (bot: any) => {
    if (typeof window !== "undefined" && !window.confirm(`Delete bot "${bot.name}"? This cannot be undone.`)) {
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api.deleteBot(bot.id);
      if (selectedBotId === bot.id) setSelectedBotId(null);
      setNotice(`Deleted bot "${bot.name}".`);
      await loadAll();
    } catch (err: any) {
      setError(err?.message || "Failed to delete bot.");
    } finally {
      setBusy(false);
    }
  };

  const handleEmergencyStopAll = async () => {
    if (typeof window !== "undefined" && !window.confirm("Stop ALL running paper trading bots immediately?")) {
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.emergencyStopAll();
      setNotice(`Emergency stop executed (${res?.stopped ?? 0} active bot(s) stopped).`);
      await loadAll();
    } catch (err: any) {
      setError(err?.message || "Emergency stop failed.");
    } finally {
      setBusy(false);
    }
  };

  const botSignals = selectedBot ? signals.filter((s) => s.bot_id === selectedBot.id) : [];

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <SurfaceCard>
        <SectionHeader
          title="Bot Control Center"
          subtitle={`Account: ${activeAccount.name} · Automated execution strictly in PAPER_TRADING mode`}
          badge={<StatusBadge label="PAPER_TRADING ONLY" tone="accent" />}
          right={
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center bg-[#080b11] border border-[#1e293b] rounded-lg p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setViewSection("bots")}
                  className={`px-2.5 py-1 rounded-md font-medium ${viewSection === "bots" ? "bg-[#1b2436] text-white" : "text-[#8492a6] hover:text-white"}`}
                >
                  Bots
                </button>
                <button
                  type="button"
                  onClick={() => setViewSection("risk")}
                  className={`px-2.5 py-1 rounded-md font-medium ${viewSection === "risk" ? "bg-[#1b2436] text-white" : "text-[#8492a6] hover:text-white"}`}
                >
                  Risk Intelligence
                </button>
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={openCreateModal}
                className="px-3 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" />
                Create Bot
              </button>
              <button
                type="button"
                disabled={busy}
                onClick={handleEmergencyStopAll}
                className="px-3 py-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-300 text-xs font-semibold flex items-center gap-1.5"
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                Emergency Stop All
              </button>
            </div>
          }
        />

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4">
          <StatTile label="Total Bots" value={String(bots.length)} />
          <StatTile label="Active Bots" value={String(activeCount)} tone="bull" />
          <StatTile label="Paused Bots" value={String(pausedCount)} tone="warn" />
          <StatTile label="Halted / Stopped" value={String(haltedCount)} tone={haltedCount > 0 ? "bear" : "neutral"} />
        </div>

        {error && (
          <div className="mt-3 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}
        {notice && (
          <div className="mt-3 p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {notice}
          </div>
        )}
      </SurfaceCard>

      {/* Create / Edit Bot Modal */}
      {formOpen && (
        <SurfaceCard className="border-terminal-accent/60">
          <SectionHeader
            title={editingBotId ? "Edit Trading Bot" : "Create AI Paper Trading Bot"}
            subtitle="Choose strategy, custom timeframe (1m–1d), pairs, and risk limits"
            right={
              <button
                type="button"
                onClick={() => setFormOpen(false)}
                className="p-1 rounded-lg text-[#8492a6] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            }
          />
          <form onSubmit={handleSaveBot} className="mt-4 space-y-4 text-xs">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              <div>
                <label className="block text-[#8492a6] mb-1">Bot Name</label>
                <input
                  type="text"
                  value={formName}
                  onChange={(e) => setFormName(e.target.value)}
                  placeholder="e.g. BTC 15m Momentum Bot"
                  className="w-full px-3 py-2 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
                />
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Strategy</label>
                <select
                  value={formStrategyId}
                  onChange={(e) => setFormStrategyId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
                >
                  {strategies.length === 0 && <option value="">No strategies found — create one in Strategy Lab</option>}
                  {strategies.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name} (v{s.version} · {s.approval_status || "DRAFT"})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Timeframe</label>
                <div className="grid grid-cols-6 gap-1">
                  {BOT_TIMEFRAMES.map((tf) => (
                    <button
                      key={tf}
                      type="button"
                      onClick={() => setFormTimeframe(tf)}
                      className={`py-2 rounded-lg font-mono font-semibold border transition ${
                        formTimeframe === tf
                          ? "bg-terminal-accent border-terminal-accent text-white"
                          : "bg-[#080b11] border-[#1e293b] text-[#8492a6] hover:text-white"
                      }`}
                    >
                      {tf}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <label className="text-[#8492a6]">Trading Pairs</label>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setFormPairsMode("SPECIFIC")}
                    className={`px-2.5 py-1 rounded border ${
                      formPairsMode === "SPECIFIC"
                        ? "bg-[#1b2436] border-terminal-accent text-white"
                        : "bg-[#080b11] border-[#1e293b] text-[#8492a6]"
                    }`}
                  >
                    Selected Pairs
                  </button>
                  <button
                    type="button"
                    onClick={() => setFormPairsMode("ALL_COMPATIBLE")}
                    className={`px-2.5 py-1 rounded border ${
                      formPairsMode === "ALL_COMPATIBLE"
                        ? "bg-[#1b2436] border-terminal-accent text-white"
                        : "bg-[#080b11] border-[#1e293b] text-[#8492a6]"
                    }`}
                  >
                    All Compatible Markets
                  </button>
                </div>
              </div>
              {formPairsMode === "SPECIFIC" && (
                <div className="flex flex-wrap gap-1.5">
                  {availableSymbols.map((sym) => {
                    const active = formSymbols.includes(sym);
                    return (
                      <button
                        key={sym}
                        type="button"
                        onClick={() => toggleSymbol(sym)}
                        className={`px-2.5 py-1 rounded-md font-mono border transition ${
                          active
                            ? "bg-emerald-500/20 border-emerald-500/50 text-emerald-300"
                            : "bg-[#080b11] border-[#1e293b] text-[#8492a6] hover:text-white"
                        }`}
                      >
                        {sym}
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-6 gap-3">
              <div>
                <label className="block text-[#8492a6] mb-1">Cap. Alloc ($)</label>
                <input type="number" step="100" value={formCapAlloc} onChange={(e) => setFormCapAlloc(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Risk / Trade %</label>
                <input type="number" step="0.1" value={formRiskPct} onChange={(e) => setFormRiskPct(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Max Open Pos.</label>
                <input type="number" value={formMaxOpen} onChange={(e) => setFormMaxOpen(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Max Daily Trades</label>
                <input type="number" value={formMaxDaily} onChange={(e) => setFormMaxDaily(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Max DD %</label>
                <input type="number" step="0.5" value={formMaxDd} onChange={(e) => setFormMaxDd(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              </div>
              <div>
                <label className="block text-[#8492a6] mb-1">Max Spread bps</label>
                <input type="number" value={formMaxSpread} onChange={(e) => setFormMaxSpread(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-[#1e293b]">
              {!editingBotId ? (
                <label className="flex items-center gap-2 text-[#cbd5e1] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={formEnableNow}
                    onChange={(e) => setFormEnableNow(e.target.checked)}
                    className="accent-terminal-accent"
                  />
                  Start bot immediately in PAPER_TRADING mode
                </label>
              ) : (
                <span className="text-[#8492a6]">Updating timeframe or strategy resets bar cache and scans immediately.</span>
              )}
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setFormOpen(false)}
                  className="px-3 py-1.5 rounded-lg bg-[#141b29] border border-[#1e293b] text-[#cbd5e1]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={busy}
                  className="px-4 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white font-semibold"
                >
                  {busy ? "Saving..." : editingBotId ? "Save Changes" : "Create Bot"}
                </button>
              </div>
            </div>
          </form>
        </SurfaceCard>
      )}

      {viewSection === "risk" ? (
        <RiskDashboardView activeAccount={activeAccount} />
      ) : bots.length === 0 ? (
        <EmptyState
          icon={<Bot className="w-8 h-8" />}
          title="No Trading Bots Configured"
          description="Click Create Bot above or build a strategy in Strategy Lab to deploy an automated paper-trading bot."
          action={
            <button
              type="button"
              onClick={openCreateModal}
              className="px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> Create Bot
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Bot Cards */}
          <div className="lg:col-span-7 space-y-3">
            {bots.map((b) => {
              const stats = b.stats || {};
              const netPnl = Number(stats.net_pnl ?? 0);
              const totalTrades = stats.trades_count ?? stats.total_trades ?? 0;
              const winRate =
                stats.win_rate !== undefined
                  ? Number(stats.win_rate)
                  : totalTrades > 0
                  ? (Number(stats.wins ?? 0) / totalTrades) * 100
                  : 0;
              return (
                <div
                  key={b.id}
                  onClick={() => setSelectedBotId(b.id)}
                  className={`cursor-pointer rounded-xl border p-4 transition ${
                    selectedBot?.id === b.id
                      ? "bg-[#141b29] border-terminal-accent"
                      : "bg-[#0f141e] border-[#1e293b] hover:border-[#334155]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-semibold text-white">{b.name}</span>
                        <StatusBadge
                          label={b.status === "ACTIVE" ? "Running" : b.status === "PAUSED" ? "Paused" : b.status === "HALTED" ? "Error / Halted" : "Stopped"}
                          tone={b.status === "ACTIVE" ? "bull" : b.status === "PAUSED" ? "warn" : "bear"}
                        />
                        <StatusBadge label="PAPER_TRADING" tone="accent" />
                      </div>
                      <div className="text-xs text-[#8492a6] mt-1 font-mono">
                        {b.pairs_mode === "ALL_COMPATIBLE" ? "ALL COMPATIBLE" : (b.symbols || []).join(", ")} ·{" "}
                        <span className="text-white font-semibold">{b.timeframe}</span> ·{" "}
                        {b.strategy_name || "Strategy"} v{b.strategy_version || 1}
                      </div>
                      {b.halt_reason && (
                        <div className="text-[11px] text-red-400 mt-1">Halt: {b.halt_reason}</div>
                      )}
                      {stats.last_scan_summary && (
                        <div className="text-[11px] text-[#8492a6] mt-1">Last scan: {stats.last_scan_summary}</div>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5">
                      {b.status !== "ACTIVE" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleAction(b.id, "enable");
                          }}
                          className="p-1.5 rounded-lg bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30"
                          title="Start Bot"
                        >
                          <Play className="w-3.5 h-3.5" />
                        </button>
                      )}
                      {b.status === "ACTIVE" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleAction(b.id, "pause");
                          }}
                          className="p-1.5 rounded-lg bg-amber-500/20 text-amber-300 hover:bg-amber-500/30"
                          title="Pause Bot"
                        >
                          <Pause className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={busy}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleAction(b.id, "stop");
                        }}
                        className="p-1.5 rounded-lg bg-red-500/20 text-red-300 hover:bg-red-500/30"
                        title="Stop Bot"
                      >
                        <Square className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy || scanningId === b.id}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleScanNow(b);
                        }}
                        className="p-1.5 rounded-lg bg-blue-500/20 text-blue-300 hover:bg-blue-500/30"
                        title="Scan Live Market Now"
                      >
                        <Radar className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={(e) => {
                          e.stopPropagation();
                          openEditModal(b);
                        }}
                        className="p-1.5 rounded-lg bg-[#1b2436] text-[#cbd5e1] hover:text-white"
                        title="Edit Bot & Timeframe"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleAction(b.id, "duplicate");
                        }}
                        className="p-1.5 rounded-lg bg-[#1b2436] text-[#8492a6] hover:text-white"
                        title="Duplicate Bot"
                      >
                        <Copy className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteBot(b);
                        }}
                        className="p-1.5 rounded-lg bg-[#1b2436] text-[#8492a6] hover:text-red-400"
                        title="Delete Bot"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2 mt-3 pt-3 border-t border-[#1e293b] text-xs font-mono">
                    <div>
                      <span className="text-[#8492a6] block text-[10px]">Net P&amp;L</span>
                      <span className={netPnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                        {netPnl >= 0 ? "+" : ""}${netPnl.toFixed(2)}
                      </span>
                    </div>
                    <div>
                      <span className="text-[#8492a6] block text-[10px]">Win Rate</span>
                      <span className="text-white">{winRate.toFixed(1)}%</span>
                    </div>
                    <div>
                      <span className="text-[#8492a6] block text-[10px]">Trades / Signals</span>
                      <span className="text-white">
                        {totalTrades} / {stats.signals_count ?? 0}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Detailed Bot Inspector */}
          <div className="lg:col-span-5 space-y-4">
            {selectedBot && (
              <SurfaceCard className="space-y-3">
                <SectionHeader
                  title={`Bot Inspector: ${selectedBot.name}`}
                  right={
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => openEditModal(selectedBot)}
                        className="px-2.5 py-1 rounded bg-[#141b29] border border-[#1e293b] text-xs text-white hover:border-terminal-accent flex items-center gap-1"
                      >
                        <Pencil className="w-3 h-3" /> Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => onSelectSymbolAndOpenChart((selectedBot.symbols || ["BTC-USD"])[0])}
                        className="text-xs text-terminal-accent hover:underline"
                      >
                        Open Chart →
                      </button>
                    </div>
                  }
                />

                {/* Quick Timeframe Switcher */}
                <div className="p-2.5 rounded-lg bg-[#080b11] border border-[#1e293b] space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-[#8492a6]">Bot Timeframe</span>
                    <button
                      type="button"
                      disabled={busy || scanningId === selectedBot.id}
                      onClick={() => handleScanNow(selectedBot)}
                      className="px-2.5 py-1 rounded bg-terminal-accent/20 text-terminal-accent hover:bg-terminal-accent/30 font-semibold flex items-center gap-1"
                    >
                      <Radar className="w-3 h-3" />
                      {scanningId === selectedBot.id ? "Scanning..." : "Scan Now"}
                    </button>
                  </div>
                  <div className="grid grid-cols-6 gap-1">
                    {BOT_TIMEFRAMES.map((tf) => (
                      <button
                        key={tf}
                        type="button"
                        disabled={busy}
                        onClick={() => handleQuickTimeframe(selectedBot, tf)}
                        className={`py-1.5 rounded font-mono font-semibold border transition ${
                          selectedBot.timeframe === tf
                            ? "bg-terminal-accent border-terminal-accent text-white"
                            : "bg-[#141b29] border-[#1e293b] text-[#8492a6] hover:text-white"
                        }`}
                      >
                        {tf}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Inspector Sub-Tabs */}
                <div className="flex items-center gap-1 border-b border-[#1e293b] pb-2 text-xs">
                  {(
                    [
                      { id: "signals", label: `Signals & Logs (${(activity?.signals || botSignals).length})` },
                      { id: "trades", label: `Trades (${activity?.trades?.length ?? 0})` },
                      { id: "risk", label: "Risk & Config" },
                    ] as const
                  ).map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setInspectorTab(t.id)}
                      className={`px-2.5 py-1 rounded-md font-medium ${
                        inspectorTab === t.id
                          ? "bg-[#1b2436] text-white border border-[#334155]"
                          : "text-[#8492a6] hover:text-white"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>

                {inspectorTab === "risk" && (
                  <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
                    <div className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                      <span className="text-[#8492a6]">Capital Alloc: </span>
                      <span className="text-white">${Number(selectedBot.risk_config?.capital_allocation ?? 100000).toLocaleString()}</span>
                    </div>
                    <div className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                      <span className="text-[#8492a6]">Risk / Trade: </span>
                      <span className="text-white">{selectedBot.risk_config?.risk_per_trade_pct ?? 1}%</span>
                    </div>
                    <div className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                      <span className="text-[#8492a6]">Max Open: </span>
                      <span className="text-white">{selectedBot.risk_config?.max_open_positions ?? 5}</span>
                    </div>
                    <div className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                      <span className="text-[#8492a6]">Max DD: </span>
                      <span className="text-white">{selectedBot.risk_config?.max_drawdown_pct ?? 15}%</span>
                    </div>
                    <div className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                      <span className="text-[#8492a6]">Daily Loss Cap: </span>
                      <span className="text-white">{selectedBot.risk_config?.max_daily_loss_pct ?? 4}%</span>
                    </div>
                    <div className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                      <span className="text-[#8492a6]">Strategy State: </span>
                      <span className={activity?.strategy_approval_status === "APPROVED" ? "text-emerald-400" : "text-amber-300"}>
                        {activity?.strategy_approval_status || "DRAFT"} (v{selectedBot.strategy_version})
                      </span>
                    </div>
                  </div>
                )}

                {inspectorTab === "trades" && (
                  <div className="space-y-2 max-h-72 overflow-y-auto text-xs">
                    {!activity?.trades?.length ? (
                      <div className="text-[#8492a6] py-4 text-center">No closed trades recorded for this bot yet.</div>
                    ) : (
                      activity.trades.map((tr: any) => (
                        <div key={tr.id} className="p-2 rounded-lg bg-[#141b29] border border-[#1e293b] flex items-center justify-between font-mono text-[11px]">
                          <div>
                            <span className="text-white font-semibold">{tr.symbol}</span>{" "}
                            <span className={tr.side === "BUY" ? "text-emerald-400" : "text-red-400"}>{tr.side}</span>{" "}
                            <span className="text-[#8492a6]">qty {tr.quantity}</span>
                            <div className="text-[10px] text-[#8492a6]">{tr.close_reason}</div>
                          </div>
                          <span className={tr.net_pnl >= 0 ? "text-emerald-400 font-semibold" : "text-red-400 font-semibold"}>
                            {tr.net_pnl >= 0 ? "+" : ""}${Number(tr.net_pnl).toFixed(2)}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {inspectorTab === "signals" && (
                  <div>
                    <div className="text-xs font-semibold text-white mb-2 flex items-center gap-1.5">
                      <Radio className="w-3.5 h-3.5 text-terminal-accent" />
                      Recent Signals &amp; Event Logs
                    </div>
                    <div className="space-y-2 max-h-72 overflow-y-auto">
                      {activity?.notifications?.slice(0, 5).map((n: any) => (
                        <div key={n.id} className="p-2 rounded-lg bg-[#0d121b] border border-[#1e293b] text-[11px]">
                          <div className="font-semibold text-cyan-300">{n.title}</div>
                          <div className="text-[#8492a6]">{n.message}</div>
                        </div>
                      ))}
                      {(activity?.signals || botSignals).length === 0 ? (
                        <div className="text-xs text-[#8492a6] py-4 text-center">
                          No signals recorded for this bot yet. Click Scan Now to evaluate live candles.
                        </div>
                      ) : (
                        (activity?.signals || botSignals).slice(0, 15).map((s: any) => (
                          <div
                            key={s.id}
                            className="p-2.5 rounded-lg bg-[#141b29] border border-[#1e293b] text-xs space-y-1"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-white">
                                {s.symbol} · {s.side} ({s.timeframe})
                              </span>
                              <StatusBadge
                                label={s.action}
                                tone={s.action === "EXECUTED" ? "bull" : s.action === "SKIPPED" ? "warn" : "bear"}
                              />
                            </div>
                            <div className="text-[11px] text-[#8492a6]">{s.reason_text}</div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </SurfaceCard>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
