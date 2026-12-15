"use client";

import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Copy, FlaskConical, Layers, Plus, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { EmptyState, SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  onOpenBuilder: () => void;
  onOpenBacktest: () => void;
}

export default function MyStrategiesView({ onOpenBuilder, onOpenBacktest }: Props) {
  const [strategies, setStrategies] = useState<any[]>([]);
  const [prebuilt, setPrebuilt] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, p] = await Promise.all([
        api.getStrategies().catch(() => []),
        api.getPrebuiltStrategies().catch(() => []),
      ]);
      setStrategies(s || []);
      setPrebuilt(p || []);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleClone = async (item: any) => {
    setBusyId(item.id);
    setMsg(null);
    try {
      await api.createStrategy({
        name: `${item.name} (Starter)`,
        description: item.description,
        config: item.config,
        is_prebuilt_clone: true,
      });
      setMsg(`Added "${item.name}" to My Strategies.`);
      await load();
    } finally {
      setBusyId(null);
    }
  };

  const handleApprove = async (id: string, name: string) => {
    setBusyId(id);
    setMsg(null);
    try {
      await api.approveStrategy(id, "Approved by user");
      setMsg(`"${name}" is now Approved and ready for Backtesting & Paper Bots.`);
      await load();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="p-4 lg:p-6 h-full overflow-y-auto space-y-5 max-w-6xl mx-auto">
      <SurfaceCard>
        <SectionHeader
          title="My Strategies"
          subtitle="Your saved trading rules. Create a new strategy, test it on past data, or approve it for a Paper Bot."
          badge={<StatusBadge label={`${strategies.length} Saved`} tone="accent" />}
          right={
            <button
              type="button"
              onClick={onOpenBuilder}
              className="px-3.5 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> New Strategy
            </button>
          }
        />
        {msg && (
          <div className="mt-3 p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" /> {msg}
          </div>
        )}
      </SurfaceCard>

      {loading ? (
        <div className="text-xs text-[#94a3b8] p-4">Loading your strategies...</div>
      ) : strategies.length === 0 ? (
        <EmptyState
          icon={<Layers className="w-8 h-8" />}
          title="Create your first strategy to get started."
          description="Use the guided Strategy Builder or pick a ready-made starter template below."
          action={
            <button
              type="button"
              onClick={onOpenBuilder}
              className="px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white text-xs font-semibold"
            >
              Open Strategy Builder
            </button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {strategies.map((s) => {
            const approved = s.approval_status === "APPROVED";
            return (
              <SurfaceCard key={s.id} className="flex flex-col justify-between space-y-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-white truncate">{s.name}</span>
                    <StatusBadge
                      label={approved ? "Approved" : "Draft"}
                      tone={approved ? "bull" : "warn"}
                    />
                  </div>
                  <p className="text-xs text-[#94a3b8] line-clamp-2">
                    {s.explanation_en || s.description || "Custom trading strategy"}
                  </p>
                  <div className="text-[11px] font-mono text-[#64748b]">
                    {(s.dsl?.market_scope?.instruments || ["BTC-USD"]).join(", ")} · {s.config?.timeframe || "15m"} · v{s.version}
                  </div>
                </div>
                <div className="pt-3 border-t border-[#1e293b] flex flex-wrap items-center gap-1.5 text-xs">
                  <button
                    type="button"
                    onClick={onOpenBacktest}
                    className="px-2.5 py-1 rounded bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-white inline-flex items-center gap-1"
                  >
                    <FlaskConical className="w-3 h-3 text-terminal-accent" /> Test
                  </button>
                  {!approved && (
                    <button
                      type="button"
                      disabled={busyId === s.id}
                      onClick={() => handleApprove(s.id, s.name)}
                      className="px-2.5 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 inline-flex items-center gap-1"
                    >
                      <ShieldCheck className="w-3 h-3" /> Approve
                    </button>
                  )}
                </div>
              </SurfaceCard>
            );
          })}
        </div>
      )}

      {/* Starter Templates */}
      {prebuilt.length > 0 && (
        <SurfaceCard className="space-y-3">
          <SectionHeader
            title="Beginner Starter Templates"
            subtitle="Ready-made strategies you can add in one click"
          />
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {prebuilt.slice(0, 6).map((p) => (
              <div key={p.id} className="p-3 rounded-xl bg-[#0d121b] border border-[#1e293b] flex flex-col justify-between space-y-2">
                <div>
                  <div className="text-xs font-semibold text-white">{p.name}</div>
                  <p className="text-[11px] text-[#94a3b8] mt-1 line-clamp-2">{p.description}</p>
                </div>
                <button
                  type="button"
                  disabled={busyId === p.id}
                  onClick={() => handleClone(p)}
                  className="w-full py-1.5 rounded bg-[#141b29] hover:bg-terminal-accent border border-[#1e293b] text-xs font-semibold text-white inline-flex items-center justify-center gap-1"
                >
                  <Copy className="w-3 h-3" /> {busyId === p.id ? "Adding..." : "Use This Template"}
                </button>
              </div>
            ))}
          </div>
        </SurfaceCard>
      )}
    </div>
  );
}
