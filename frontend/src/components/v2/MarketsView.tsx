"use client";

import React, { useEffect, useMemo, useState } from "react";
import { ArrowRight, Search } from "lucide-react";
import { Instrument, MarketTick } from "@/types/trading";
import { HelpTooltip } from "@/components/ui/BeginnerUI";
import { SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  instruments: Instrument[];
  ticks: Record<string, MarketTick>;
  onSelectSymbolAndTrade: (symbol: string) => void;
}

const CATEGORIES = [
  { id: "all", label: "All Markets" },
  { id: "crypto", label: "Crypto (24/7)" },
  { id: "equity", label: "Indian Stocks & Indices" },
  { id: "futures", label: "Gold, Silver & Commodities" },
  { id: "forex", label: "Currencies (Forex)" },
] as const;

export default function MarketsView({ instruments, ticks, onSelectSymbolAndTrade }: Props) {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<string>("all");

  useEffect(() => {
    try {
      localStorage.setItem("apexpaper_explored_markets", "1");
    } catch {
      // ignore
    }
  }, []);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return instruments.filter((inst) => {
      if (category !== "all" && inst.asset_class !== category) return false;
      if (!q) return true;
      return (
        inst.symbol.toLowerCase().includes(q) ||
        inst.name.toLowerCase().includes(q) ||
        inst.exchange.toLowerCase().includes(q)
      );
    });
  }, [instruments, category, search]);

  return (
    <div className="p-4 lg:p-6 h-full overflow-y-auto space-y-4 max-w-6xl mx-auto">
      <SurfaceCard className="space-y-4">
        <SectionHeader
          title="Explore Markets"
          subtitle="Pick any asset to see its chart and practice buying or selling with virtual money (LIVE = real-time, DELAYED/DERIVED = estimated)."
          badge={<StatusBadge label={`${filtered.length} Assets`} tone="accent" />}
        />

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {CATEGORIES.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setCategory(c.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                  category === c.id
                    ? "bg-terminal-accent text-white"
                    : "bg-[#0d121b] border border-[#1e293b] text-[#94a3b8] hover:text-white"
                }`}
              >
                {c.label}
              </button>
            ))}
          </div>

          <div className="relative w-full sm:w-64">
            <Search className="w-4 h-4 text-[#64748b] absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search Bitcoin, Nifty, Gold..."
              className="w-full pl-9 pr-3 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white focus:outline-none focus:border-terminal-accent"
            />
          </div>
        </div>
      </SurfaceCard>

      {filtered.length === 0 ? (
        <SurfaceCard className="p-8 text-center text-sm text-[#94a3b8]">
          No markets match "{search}". Try clearing the search box or choosing "All Markets".
        </SurfaceCard>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
          {filtered.map((inst) => {
            const t = ticks[inst.symbol] || inst.tick;
            const chg = t?.change_24h_pct ?? 0;
            const feed = t?.feed_status || "CONNECTING";
            return (
              <SurfaceCard
                key={inst.symbol}
                className="flex flex-col justify-between space-y-3 hover:border-terminal-accent/50 transition"
              >
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-bold text-white">{inst.symbol}</span>
                    <StatusBadge
                      label={feed}
                      tone={feed === "LIVE" ? "bull" : feed === "DELAYED" || feed === "DERIVED" ? "warn" : "neutral"}
                    />
                  </div>
                  <div className="text-xs text-[#94a3b8]">{inst.name}</div>
                  <div className="text-[11px] text-[#64748b]">
                    {inst.exchange} · Hours: {inst.market_hours}
                  </div>
                </div>

                <div className="pt-2 border-t border-[#1e293b] flex items-center justify-between">
                  <div className="font-mono">
                    <div className="text-sm font-bold text-white">
                      {t ? `${inst.quote_asset === "INR" ? "₹" : "$"}${t.price.toLocaleString()}` : "—"}
                    </div>
                    <div className={`text-xs font-semibold ${chg >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {chg >= 0 ? "+" : ""}
                      {chg.toFixed(2)}%
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onSelectSymbolAndTrade(inst.symbol)}
                    className="px-3 py-1.5 rounded-lg bg-[#141b29] hover:bg-terminal-accent border border-[#1e293b] text-xs font-semibold text-white inline-flex items-center gap-1 transition"
                  >
                    Open Chart <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>
              </SurfaceCard>
            );
          })}
        </div>
      )}
    </div>
  );
}
