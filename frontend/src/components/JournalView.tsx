"use client";

import React, { useState } from "react";
import { Save } from "lucide-react";
import { api } from "@/lib/api";
import { Trade } from "@/types/trading";

interface Props {
  trades: Trade[];
  onRefresh: () => void;
}

export default function JournalView({ trades, onRefresh }: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [tag, setTag] = useState("");
  const [notes, setNotes] = useState("");
  const [rating, setRating] = useState<number>(3);
  const [saving, setSaving] = useState(false);
  const [search, setSearch] = useState("");
  const [sideFilter, setSideFilter] = useState<"ALL" | "LONG" | "SHORT">("ALL");

  const filteredTrades = trades.filter((t) => {
    if (sideFilter !== "ALL" && t.side !== sideFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      return (
        t.symbol.toLowerCase().includes(q) ||
        (t.strategy_tag || "").toLowerCase().includes(q) ||
        (t.notes || "").toLowerCase().includes(q)
      );
    }
    return true;
  });

  const startEdit = (t: Trade) => {
    setEditingId(t.id);
    setTag(t.strategy_tag || "");
    setNotes(t.notes || "");
    setRating(t.rating || 3);
  };

  const handleSave = async (tradeId: string) => {
    setSaving(true);
    try {
      await api.updateTradeJournal(tradeId, {
        strategy_tag: tag || null,
        notes: notes || null,
        rating,
      });
      setEditingId(null);
      onRefresh();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-white">Trading Journal</h2>
          <p className="text-xs text-terminal-muted">
            Review closed trades, annotate setups, tag strategies, and track R-multiples.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter symbol, tag, notes..."
            className="px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white placeholder-[#8492a6] w-44"
          />
          <select
            value={sideFilter}
            onChange={(e) => setSideFilter(e.target.value as any)}
            className="px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white"
          >
            <option value="ALL">All Sides</option>
            <option value="LONG">LONG</option>
            <option value="SHORT">SHORT</option>
          </select>
        </div>
      </div>

      {filteredTrades.length === 0 ? (
        <div className="bg-terminal-panel border border-terminal-border rounded-lg p-8 text-center text-xs text-terminal-muted">
          No closed trades match your filter. Close a position to log it in your trading journal.
        </div>
      ) : (
        <div className="space-y-2.5">
          {filteredTrades.map((t) => (
            <div
              key={t.id}
              className="bg-terminal-panel border border-terminal-border rounded-lg p-3.5 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                <div className="flex items-center gap-2.5">
                  <span className="font-bold text-white text-sm">{t.symbol}</span>
                  <span
                    className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                      t.side === "LONG"
                        ? "bg-emerald-500/15 text-terminal-bull"
                        : "bg-red-500/15 text-terminal-bear"
                    }`}
                  >
                    {t.side}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted text-[10px]">
                    {t.strategy_tag || "Untagged"}
                  </span>
                  <span className="text-[11px] text-terminal-muted">
                    {new Date(t.closed_at).toLocaleString()}
                  </span>
                </div>

                <div className="flex items-center gap-4 font-mono">
                  <span className="text-terminal-muted">
                    {t.entry_price} → {t.exit_price}
                  </span>
                  {t.r_multiple !== null && (
                    <span className="text-terminal-accent">{t.r_multiple}R</span>
                  )}
                  <span
                    className={`font-bold ${
                      t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                    }`}
                  >
                    {t.net_pnl >= 0 ? "+" : ""}${t.net_pnl.toFixed(2)}
                  </span>
                </div>
              </div>

              {editingId === t.id ? (
                <div className="mt-3 pt-3 border-t border-terminal-border space-y-2">
                  <div className="grid md:grid-cols-2 gap-2">
                    <input
                      type="text"
                      value={tag}
                      onChange={(e) => setTag(e.target.value)}
                      placeholder="Strategy tag (e.g. VWAP Reclaim)"
                      className="px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                    />
                    <select
                      value={rating}
                      onChange={(e) => setRating(Number(e.target.value))}
                      className="px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                    >
                      {[1, 2, 3, 4, 5].map((r) => (
                        <option key={r} value={r}>
                          Execution Rating: {r}/5
                        </option>
                      ))}
                    </select>
                  </div>
                  <textarea
                    rows={2}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    placeholder="Trade rationale, mistakes, emotions, lessons..."
                    className="w-full px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      onClick={() => setEditingId(null)}
                      className="px-3 py-1 rounded bg-terminal-bg border border-terminal-border text-terminal-muted"
                    >
                      Cancel
                    </button>
                    <button
                      onClick={() => handleSave(t.id)}
                      disabled={saving}
                      className="inline-flex items-center gap-1 px-3 py-1 rounded bg-terminal-accent text-white font-semibold"
                    >
                      <Save className="w-3.5 h-3.5" /> Save
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex items-center justify-between mt-2 pt-2 border-t border-terminal-border/50">
                  <p className="text-terminal-muted italic">
                    {t.notes || "No journal notes yet."}
                  </p>
                  <button
                    onClick={() => startEdit(t)}
                    className="px-2.5 py-1 rounded bg-terminal-bg border border-terminal-border text-terminal-text hover:border-terminal-accent"
                  >
                    Edit Note
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
