"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Download, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { AnalyticsSummary } from "@/types/trading";

interface Props {
  accountId: string;
}

export default function AnalyticsView({ accountId }: Props) {
  const [adv, setAdv] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [symbolFilter, setSymbolFilter] = useState("");
  const [periodTab, setPeriodTab] = useState<"daily" | "weekly" | "monthly">("daily");

  const loadAnalytics = useCallback(() => {
    setLoading(true);
    api
      .getAdvancedAnalytics(accountId, {
        ...(startDate ? { start_date: startDate } : {}),
        ...(endDate ? { end_date: endDate } : {}),
        ...(symbolFilter ? { symbol: symbolFilter } : {}),
      })
      .then(setAdv)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [accountId, startDate, endDate, symbolFilter]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const handleExportCsv = async () => {
    const csvText = await api.downloadAnalyticsCsv(accountId);
    const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `apexpaper_analytics_${accountId.slice(0, 8)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading && !adv) {
    return <div className="p-6 text-sm text-terminal-muted">Computing trading analytics...</div>;
  }
  const data: AnalyticsSummary | null = adv?.summary || null;
  if (!data) {
    return <div className="p-6 text-sm text-terminal-bear">Unable to load analytics.</div>;
  }

  const cards = [
    { label: "Total Trades", value: String(data.total_trades) },
    {
      label: "Win Rate",
      value: `${data.win_rate.toFixed(1)}%`,
      color: data.win_rate >= 50 ? "text-terminal-bull" : "text-terminal-warn",
    },
    {
      label: "Net P&L (Gross $" + Number(adv?.gross_pnl_total ?? 0).toFixed(2) + ")",
      value: `${data.net_pnl >= 0 ? "+" : ""}$${data.net_pnl.toFixed(2)}`,
      color: data.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear",
    },
    { label: "Profit Factor", value: data.profit_factor.toFixed(2) },
    {
      label: "Expectancy / Trade",
      value: `$${data.expectancy.toFixed(2)}`,
      color: data.expectancy >= 0 ? "text-terminal-bull" : "text-terminal-bear",
    },
    {
      label: "Average R / Sharpe",
      value: `${data.average_r !== null ? `${data.average_r.toFixed(2)}R` : "—"} · ${adv?.sharpe_ratio ?? "—"}`,
    },
    {
      label: "Max Drawdown",
      value: `${data.max_drawdown_pct.toFixed(2)}% ($${data.max_drawdown_usd.toFixed(2)})`,
      color: "text-terminal-bear",
    },
    {
      label: "Fees (Drag %) / Avg Hold",
      value: `$${data.total_fees.toFixed(2)} (${adv?.fee_drag_pct ?? 0}%) · ${adv?.avg_holding_minutes ?? "—"}m`,
    },
  ];

  // SVG Equity Curve
  const pts = data.equity_curve;
  const minEq = Math.min(...pts.map((p) => p.equity));
  const maxEq = Math.max(...pts.map((p) => p.equity));
  const span = Math.max(maxEq - minEq, 1);
  const svgPoints = pts
    .map((p, idx) => {
      const x = pts.length > 1 ? (idx / (pts.length - 1)) * 600 : 300;
      const y = 140 - ((p.equity - minEq) / span) * 120;
      return `${x},${y}`;
    })
    .join(" ");

  const periodRows: any[] =
    periodTab === "daily" ? adv?.daily_pnl || [] : periodTab === "weekly" ? adv?.weekly_pnl || [] : adv?.monthly_pnl || [];

  return (
    <div className="p-4 space-y-4 overflow-y-auto h-full">
      {/* UTC Date & Symbol Filters + CSV Export */}
      <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-terminal-muted font-semibold">UTC Filter:</span>
          <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-white" />
          <span className="text-terminal-muted">to</span>
          <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-white" />
          <input
            type="text"
            value={symbolFilter}
            onChange={(e) => setSymbolFilter(e.target.value)}
            placeholder="Filter symbol (e.g. BTC-USD)"
            className="px-2.5 py-1 rounded bg-terminal-bg border border-terminal-border text-white w-44"
          />
          {(startDate || endDate || symbolFilter) && (
            <button
              type="button"
              onClick={() => {
                setStartDate("");
                setEndDate("");
                setSymbolFilter("");
              }}
              className="px-2 py-1 rounded bg-[#141b29] text-terminal-muted hover:text-white"
            >
              Reset
            </button>
          )}
        </div>
        <button
          type="button"
          onClick={handleExportCsv}
          className="px-3 py-1.5 rounded bg-terminal-accent hover:bg-blue-600 text-white font-semibold inline-flex items-center gap-1.5"
        >
          <Download className="w-3.5 h-3.5" /> Export CSV
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {cards.map((c) => (
          <div
            key={c.label}
            className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5"
          >
            <div className="text-[11px] text-terminal-muted mb-1">{c.label}</div>
            <div className={`text-base font-bold font-mono ${c.color || "text-white"}`}>{c.value}</div>
          </div>
        ))}
      </div>

      {/* Equity Curve + Evidence-Based AI Insights */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-terminal-panel border border-terminal-border rounded-lg p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
              Equity Curve ({adv?.slippage_note})
            </h3>
            <span className="text-xs font-mono text-terminal-text">
              Sortino: {adv?.sortino_ratio ?? "—"} · Max Streak Loss: {adv?.max_consecutive_losses ?? 0}
            </span>
          </div>
          <div className="w-full h-44 bg-terminal-bg rounded border border-terminal-border/60 p-2">
            <svg viewBox="0 0 600 150" className="w-full h-full" preserveAspectRatio="none">
              <polyline
                fill="none"
                stroke="#3B82F6"
                strokeWidth="2.5"
                points={svgPoints || "0,75 600,75"}
              />
            </svg>
          </div>
        </div>

        <div className="bg-terminal-panel border border-terminal-border rounded-lg p-4 space-y-2.5 text-xs">
          <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-terminal-accent">
            <Sparkles className="w-3.5 h-3.5" /> Evidence-Based Insights
          </div>
          {(adv?.insights || []).map((ins: any, idx: number) => (
            <div key={idx} className="p-2.5 rounded bg-terminal-bg border border-terminal-border text-[#cbd5e1]">
              <span className="font-mono text-[10px] text-amber-300 block mb-0.5">[{ins.type}]</span>
              {ins.message}
            </div>
          ))}
        </div>
      </div>

      {/* Daily / Weekly / Monthly P&L + Strategy Ranking */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 text-xs">
        <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 space-y-2.5">
          <div className="flex items-center justify-between">
            <h4 className="font-semibold uppercase tracking-wider text-terminal-muted">Period P&amp;L (UTC)</h4>
            <div className="flex gap-1">
              {(["daily", "weekly", "monthly"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setPeriodTab(t)}
                  className={`px-2 py-0.5 rounded capitalize ${periodTab === t ? "bg-terminal-accent text-white" : "bg-terminal-bg text-terminal-muted"}`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>
          {periodRows.length === 0 ? (
            <div className="text-terminal-muted py-3">No closed trades in selected period.</div>
          ) : (
            <div className="space-y-1.5 max-h-48 overflow-y-auto font-mono">
              {periodRows.slice().reverse().map((r: any) => (
                <div key={r.period} className="flex items-center justify-between py-1 border-b border-terminal-border/40">
                  <span className="text-white">{r.period} ({r.trades}T · {r.wins}W)</span>
                  <span className={r.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                    {r.net_pnl >= 0 ? "+" : ""}${r.net_pnl}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 space-y-2.5">
          <h4 className="font-semibold uppercase tracking-wider text-terminal-muted">Strategy Performance Ranking</h4>
          {!(adv?.strategy_ranking || []).length ? (
            <div className="text-terminal-muted py-3">No strategy trade data yet.</div>
          ) : (
            <div className="space-y-1.5 max-h-48 overflow-y-auto font-mono">
              {adv.strategy_ranking.map((s: any, idx: number) => (
                <div key={s.strategy} className="flex items-center justify-between py-1 border-b border-terminal-border/40">
                  <div>
                    <span className="text-white font-sans font-semibold">#{idx + 1} {s.strategy}</span>
                    <span className="ml-2 text-terminal-muted">{s.trades}T · {s.win_rate}% WR · PF {s.profit_factor}</span>
                  </div>
                  <span className={s.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                    {s.net_pnl >= 0 ? "+" : ""}${s.net_pnl}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Breakdowns */}
      <div className="grid md:grid-cols-3 gap-4">
        {[
          { title: "By Symbol", items: data.by_symbol },
          { title: "By Strategy Tag", items: data.by_strategy },
          { title: "By Side", items: data.by_side },
        ].map((grp) => (
          <div
            key={grp.title}
            className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5"
          >
            <h4 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted mb-2.5">
              {grp.title}
            </h4>
            {grp.items.length === 0 ? (
              <div className="text-xs text-terminal-muted py-4">No closed trades yet.</div>
            ) : (
              <div className="space-y-2 text-xs">
                {grp.items.map((item) => (
                  <div
                    key={item.key}
                    className="flex items-center justify-between py-1 border-b border-terminal-border/40 last:border-0"
                  >
                    <div>
                      <span className="font-semibold text-white">{item.key}</span>
                      <span className="ml-2 text-[11px] text-terminal-muted">
                        {item.trades}T · {item.win_rate}% WR
                      </span>
                    </div>
                    <span
                      className={`font-mono font-semibold ${
                        item.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {item.net_pnl >= 0 ? "+" : ""}${item.net_pnl.toFixed(2)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
