"use client";

import React, { useState } from "react";
import { Save } from "lucide-react";
import { api } from "@/lib/api";
import { MarketHealth, SimulatorConfig } from "@/types/trading";

interface Props {
  config: SimulatorConfig;
  health: MarketHealth | null;
  onUpdated: (cfg: SimulatorConfig) => void;
}

export default function SettingsView({ config, health, onUpdated }: Props) {
  const [form, setForm] = useState<SimulatorConfig>(config);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      const updated = await api.updateConfig({
        maker_fee_bps: Number(form.maker_fee_bps),
        taker_fee_bps: Number(form.taker_fee_bps),
        default_spread_bps: Number(form.default_spread_bps),
        base_slippage_bps: Number(form.base_slippage_bps),
        volatility_slippage_factor: Number(form.volatility_slippage_factor),
        simulated_latency_ms: Number(form.simulated_latency_ms),
        enable_partial_fills: form.enable_partial_fills,
        partial_fill_notional_threshold: Number(form.partial_fill_notional_threshold),
        partial_fill_ratio: Number(form.partial_fill_ratio),
        stale_feed_threshold_ms: Number(form.stale_feed_threshold_ms),
        reject_on_stale_feed: form.reject_on_stale_feed,
        maintenance_margin_pct: Number(form.maintenance_margin_pct),
        mcx_premium_pct: Number(form.mcx_premium_pct),
      });
      onUpdated(updated);
      setMsg("Simulator parameters saved.");
    } catch (err: any) {
      setMsg(err.message || "Failed to save config");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto max-w-4xl">
      <div className="bg-terminal-panel border border-terminal-border rounded-lg p-5 space-y-5">
        <div className="flex items-center justify-between border-b border-terminal-border pb-3">
          <div>
            <h2 className="text-sm font-bold text-white">Simulator Engine &amp; Admin Settings</h2>
            <p className="text-xs text-terminal-muted">
              Configure realistic execution friction: fees, spread, slippage, latency, partial fills, and stale-feed protection.
            </p>
          </div>
          {health && (
            <div className="text-right text-xs font-mono">
              <div className="text-terminal-muted">Active Feed Provider</div>
              <div className={health.is_live_market_data ? "text-terminal-bull" : "text-terminal-warn"}>
                {health.provider_name} ({health.is_live_market_data ? "LIVE" : "SIMULATED"})
              </div>
            </div>
          )}
        </div>

        <form onSubmit={handleSave} className="grid md:grid-cols-3 gap-4 text-xs">
          {[
            { key: "maker_fee_bps", label: "Maker Fee (bps)" },
            { key: "taker_fee_bps", label: "Taker Fee (bps)" },
            { key: "default_spread_bps", label: "Min Spread (bps)" },
            { key: "base_slippage_bps", label: "Base Slippage (bps)" },
            { key: "volatility_slippage_factor", label: "Size Impact Factor" },
            { key: "simulated_latency_ms", label: "Simulated Latency (ms)" },
            { key: "partial_fill_notional_threshold", label: "Partial Fill Threshold ($)" },
            { key: "partial_fill_ratio", label: "Partial Fill Ratio (0-1)" },
            { key: "stale_feed_threshold_ms", label: "Stale Feed Threshold (ms)" },
            { key: "maintenance_margin_pct", label: "Maintenance Margin (%)" },
            { key: "mcx_premium_pct", label: "MCX Domestic Premium (%)" },
          ].map((f) => (
            <div key={f.key}>
              <label className="block text-terminal-muted mb-1">{f.label}</label>
              <input
                type="number"
                step="any"
                value={(form as any)[f.key]}
                onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                className="w-full px-2.5 py-1.5 font-mono rounded bg-terminal-bg border border-terminal-border text-white"
              />
            </div>
          ))}

          <div className="flex items-center gap-2 pt-4">
            <input
              type="checkbox"
              id="partial_fills"
              checked={form.enable_partial_fills}
              onChange={(e) => setForm({ ...form, enable_partial_fills: e.target.checked })}
            />
            <label htmlFor="partial_fills" className="text-terminal-text">
              Enable Partial-Fill Simulation
            </label>
          </div>

          <div className="flex items-center gap-2 pt-4">
            <input
              type="checkbox"
              id="reject_stale"
              checked={form.reject_on_stale_feed}
              onChange={(e) => setForm({ ...form, reject_on_stale_feed: e.target.checked })}
            />
            <label htmlFor="reject_stale" className="text-terminal-text">
              Reject Orders on Stale Feed
            </label>
          </div>

          <div className="md:col-span-3 flex items-center justify-between pt-3 border-t border-terminal-border">
            <span className="text-terminal-bull">{msg}</span>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white font-semibold transition"
            >
              <Save className="w-4 h-4" /> {saving ? "Saving..." : "Save Simulator Settings"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
