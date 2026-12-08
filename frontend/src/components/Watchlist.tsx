"use client";

import React, { useMemo, useState } from "react";
import { Search } from "lucide-react";
import { Instrument, MarketTick } from "@/types/trading";

interface Props {
  instruments: Instrument[];
  ticks: Record<string, MarketTick>;
  selectedSymbol: string;
  onSelect: (symbol: string) => void;
}

type AssetTab = "all" | "crypto" | "equity" | "futures" | "forex";

const TABS: { id: AssetTab; label: string }[] = [
  { id: "all", label: "All" },
  { id: "crypto", label: "Crypto" },
  { id: "equity", label: "NSE/BSE" },
  { id: "futures", label: "MCX" },
  { id: "forex", label: "Forex" },
];

export function currencySymbol(quoteAsset: string): string {
  if (quoteAsset === "INR") return "₹";
  if (quoteAsset === "JPY") return "¥";
  return "$";
}

export default function Watchlist({ instruments, ticks, selectedSymbol, onSelect }: Props) {
  const [query, setQuery] = useState("");
  const [assetTab, setAssetTab] = useState<AssetTab>("all");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return instruments.filter((i) => {
      if (assetTab !== "all" && i.asset_class !== assetTab) return false;
      if (!q) return true;
      return (
        i.symbol.toLowerCase().includes(q) ||
        i.name.toLowerCase().includes(q) ||
        i.exchange.toLowerCase().includes(q)
      );
    });
  }, [instruments, query, assetTab]);

  return (
    <div className="flex flex-col h-full bg-terminal-panel border border-terminal-border rounded-lg overflow-hidden">
      <div className="p-2.5 border-b border-terminal-border space-y-2">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
            Market Watch
          </span>
          <span className="text-[10px] text-terminal-accent font-mono">
            {filtered.length} SYMBOLS
          </span>
        </div>

        {/* Asset Class Tabs */}
        <div className="flex items-center gap-0.5 bg-terminal-bg p-0.5 rounded border border-terminal-border overflow-x-auto">
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setAssetTab(t.id)}
              className={`flex-1 px-1.5 py-1 text-[10px] font-medium rounded whitespace-nowrap transition ${
                assetTab === t.id
                  ? "bg-terminal-accent text-white font-semibold"
                  : "text-terminal-muted hover:text-white"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        <div className="relative">
          <Search className="w-3.5 h-3.5 text-terminal-muted absolute left-2.5 top-2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search symbol or exchange..."
            className="w-full pl-8 pr-2.5 py-1 text-xs rounded-md bg-terminal-bg border border-terminal-border text-white placeholder:text-terminal-muted focus:outline-none focus:border-terminal-accent"
          />
        </div>
      </div>

      <div className="grid grid-cols-3 px-2.5 py-1.5 text-[10px] uppercase tracking-wider text-terminal-muted border-b border-terminal-border/60">
        <span>Symbol</span>
        <span className="text-right">Last</span>
        <span className="text-right">24h %</span>
      </div>

      <div className="flex-1 overflow-y-auto divide-y divide-terminal-border/40">
        {filtered.map((inst) => {
          const tick = ticks[inst.symbol] || inst.tick;
          const active = inst.symbol === selectedSymbol;
          const chg = tick?.change_24h_pct ?? 0;
          const cSym = currencySymbol(inst.quote_asset);
          return (
            <button
              key={inst.symbol}
              onClick={() => onSelect(inst.symbol)}
              title={`${inst.name} (${inst.exchange}) · ${inst.market_hours || "24/7"}`}
              className={`w-full grid grid-cols-3 items-center px-2.5 py-2 text-left transition ${
                active ? "bg-terminal-hover border-l-2 border-l-terminal-accent" : "hover:bg-terminal-card"
              }`}
            >
              <div className="min-w-0 pr-1">
                <div className="flex items-center gap-1">
                  <span className="text-xs font-semibold text-white truncate">
                    {inst.base_asset}
                  </span>
                  <span className="text-[9px] px-1 rounded bg-terminal-bg text-terminal-muted border border-terminal-border/60">
                    {inst.exchange}
                  </span>
                </div>
                <div className="flex items-center gap-1">
                  <span className="text-[10px] text-terminal-muted truncate">{inst.symbol}</span>
                  {tick?.feed_status && tick.feed_status !== "LIVE" && (
                    <span
                      className={`text-[8px] px-1 rounded font-mono ${
                        tick.feed_status === "DERIVED"
                          ? "bg-amber-500/15 text-amber-400"
                          : tick.feed_status === "DELAYED"
                          ? "bg-blue-500/15 text-blue-400"
                          : tick.feed_status === "MARKET CLOSED"
                          ? "bg-slate-500/20 text-slate-400"
                          : "bg-red-500/15 text-red-400"
                      }`}
                    >
                      {tick.feed_status}
                    </span>
                  )}
                </div>
              </div>
              <div className="text-right font-mono text-xs text-terminal-text">
                {tick
                  ? `${cSym}${tick.price.toLocaleString(undefined, {
                      minimumFractionDigits: Math.min(inst.price_precision, 2),
                      maximumFractionDigits: inst.price_precision,
                    })}`
                  : "—"}
              </div>
              <div className="text-right font-mono text-[11px] font-semibold">
                {tick ? (
                  <span
                    className={`inline-block px-1.5 py-0.5 rounded ${
                      chg >= 0
                        ? "bg-emerald-500/10 text-terminal-bull"
                        : "bg-red-500/10 text-terminal-bear"
                    }`}
                  >
                    {chg >= 0 ? "+" : ""}
                    {chg.toFixed(2)}%
                  </span>
                ) : (
                  "—"
                )}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
