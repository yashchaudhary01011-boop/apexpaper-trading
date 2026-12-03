"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AnalyticsSummary } from "@/types/trading";

interface Props {
  accountId: string;
}

export default function AnalyticsView({ accountId }: Props) {
  const [data, setData] = useState<AnalyticsSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .getAnalytics(accountId)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [accountId]);

  if (loading) {
    return <div className="p-6 text-sm text-terminal-muted">Computing trading analytics...</div>;
  }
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
      label: "Net P&L",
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
      label: "Average R",
      value: data.average_r !== null ? `${data.average_r.toFixed(2)}R` : "—",
    },
    {
      label: "Max Drawdown",
      value: `${data.max_drawdown_pct.toFixed(2)}% ($${data.max_drawdown_usd.toFixed(2)})`,
      color: "text-terminal-bear",
    },
    { label: "Total Fees Paid", value: `$${data.total_fees.toFixed(2)}` },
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

  return (
    <div className="p-4 space-y-4 overflow-y-auto h-full">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {cards.map((c) => (
          <div
            key={c.label}
            className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5"
          >
            <div className="text-[11px] text-terminal-muted mb-1">{c.label}</div>
            <div className={`text-lg font-bold font-mono ${c.color || "text-white"}`}>{c.value}</div>
          </div>
        ))}
      </div>

      {/* Equity Curve */}
      <div className="bg-terminal-panel border border-terminal-border rounded-lg p-4">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
            Equity Curve
          </h3>
          <span className="text-xs font-mono text-terminal-text">
            Range: ${minEq.toLocaleString()} – ${maxEq.toLocaleString()}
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
