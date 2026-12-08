"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Bot, Play, Pause, Square, ShieldAlert, Radio, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { TradingAccount } from "@/types/trading";
import { EmptyState, PlannedBadge, SectionHeader, StatTile, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  activeAccount: TradingAccount;
  onSelectSymbolAndOpenChart: (symbol: string) => void;
}

export default function BotControlCenterView({ activeAccount, onSelectSymbolAndOpenChart }: Props) {
  const [bots, setBots] = useState<any[]>([]);
  const [signals, setSignals] = useState<any[]>([]);
  const [selectedBot, setSelectedBot] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [b, sig] = await Promise.all([api.getBots(), api.getBotSignals()]);
      setBots(b || []);
      setSignals(sig || []);
      if (!selectedBot && b?.length > 0) setSelectedBot(b[0]);
    } catch {
      // ignore transient errors
    }
  }, [selectedBot]);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, 8000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const activeCount = bots.filter((b) => b.status === "ACTIVE").length;
  const pausedCount = bots.filter((b) => b.status === "PAUSED").length;
  const haltedCount = bots.filter((b) => b.status === "HALTED" || b.status === "STOPPED").length;

  const handleAction = async (botId: string, action: "START" | "PAUSE" | "STOP") => {
    setBusy(true);
    try {
      await api.botAction(botId, action);
      await loadAll();
    } finally {
      setBusy(false);
    }
  };

  const handleEmergencyStopAll = async () => {
    setBusy(true);
    try {
      await api.emergencyStopAll();
      await loadAll();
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
            <button
              type="button"
              disabled={busy}
              onClick={handleEmergencyStopAll}
              className="px-3 py-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-300 text-xs font-semibold flex items-center gap-1.5"
            >
              <ShieldAlert className="w-3.5 h-3.5" />
              Emergency Stop All
            </button>
          }
        />

        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4">
          <StatTile label="Total Bots" value={String(bots.length)} />
          <StatTile label="Active Bots" value={String(activeCount)} tone="bull" />
          <StatTile label="Paused Bots" value={String(pausedCount)} tone="warn" />
          <StatTile label="Halted / Stopped" value={String(haltedCount)} tone={haltedCount > 0 ? "bear" : "neutral"} />
        </div>
      </SurfaceCard>

      {bots.length === 0 ? (
        <EmptyState
          icon={<Bot className="w-8 h-8" />}
          title="No Trading Bots Configured"
          description="Create a strategy in Strategy Lab or ApexPilot and deploy an automated paper-trading bot."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Bot Cards */}
          <div className="lg:col-span-7 space-y-3">
            {bots.map((b) => {
              const stats = b.stats || {};
              const netPnl = Number(stats.net_pnl ?? 0);
              return (
                <div
                  key={b.id}
                  onClick={() => setSelectedBot(b)}
                  className={`cursor-pointer rounded-xl border p-4 transition ${
                    selectedBot?.id === b.id
                      ? "bg-[#141b29] border-terminal-accent"
                      : "bg-[#0f141e] border-[#1e293b] hover:border-[#334155]"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-white">{b.name}</span>
                        <StatusBadge
                          label={b.status}
                          tone={b.status === "ACTIVE" ? "bull" : b.status === "PAUSED" ? "warn" : "bear"}
                        />
                        <StatusBadge label="PAPER_TRADING" tone="accent" />
                      </div>
                      <div className="text-xs text-[#8492a6] mt-1 font-mono">
                        {(b.symbols || []).join(", ")} · {b.timeframe} · Strategy v{b.strategy_version || 1}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {b.status !== "ACTIVE" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={(e) => {
                            e.stopPropagation();
                            handleAction(b.id, "START");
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
                            handleAction(b.id, "PAUSE");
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
                          handleAction(b.id, "STOP");
                        }}
                        className="p-1.5 rounded-lg bg-red-500/20 text-red-300 hover:bg-red-500/30"
                        title="Stop Bot"
                      >
                        <Square className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={async (e) => {
                          e.stopPropagation();
                          await api.deleteBot(b.id);
                          loadAll();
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
                      <span className="text-white">{Number(stats.win_rate ?? 0).toFixed(1)}%</span>
                    </div>
                    <div>
                      <span className="text-[#8492a6] block text-[10px]">Trades</span>
                      <span className="text-white">{stats.total_trades ?? 0}</span>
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
                    <button
                      type="button"
                      onClick={() => onSelectSymbolAndOpenChart((selectedBot.symbols || ["BTC-USD"])[0])}
                      className="text-xs text-terminal-accent hover:underline"
                    >
                      Open Chart →
                    </button>
                  }
                />

                <div className="flex items-center justify-between text-xs py-1 border-b border-[#1e293b]">
                  <span className="text-[#8492a6]">Dedicated Risk Events &amp; Bot Equity Curve</span>
                  <PlannedBadge label="V2 Phase 3/6" />
                </div>

                <div>
                  <div className="text-xs font-semibold text-white mb-2 flex items-center gap-1.5">
                    <Radio className="w-3.5 h-3.5 text-terminal-accent" />
                    Recent Signals ({botSignals.length})
                  </div>
                  <div className="space-y-2 max-h-72 overflow-y-auto">
                    {botSignals.length === 0 ? (
                      <div className="text-xs text-[#8492a6] py-4 text-center">
                        No signals recorded for this bot yet.
                      </div>
                    ) : (
                      botSignals.slice(0, 15).map((s) => (
                        <div
                          key={s.id}
                          className="p-2.5 rounded-lg bg-[#141b29] border border-[#1e293b] text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-white">
                              {s.symbol} · {s.side}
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
              </SurfaceCard>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
