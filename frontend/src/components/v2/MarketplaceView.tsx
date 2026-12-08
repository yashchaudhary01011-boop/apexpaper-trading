"use client";

import React, { useEffect, useState } from "react";
import { BookMarked, Copy, CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { PlannedBadge, SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  onCloned?: () => void;
}

export default function MarketplaceView({ onCloned }: Props) {
  const [prebuilt, setPrebuilt] = useState<any[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  useEffect(() => {
    api
      .getPrebuiltStrategies()
      .then((res) => setPrebuilt(res || []))
      .catch(() => {});
  }, []);

  const handleClone = async (item: any) => {
    setBusyId(item.id);
    setMsg(null);
    try {
      await api.createStrategy({
        name: `${item.name} (Clone)`,
        description: item.description,
        config: item.config,
        is_prebuilt_clone: true,
      });
      setMsg(`Cloned "${item.name}" into your Strategy Lab.`);
      onCloned?.();
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <SurfaceCard>
        <SectionHeader
          title="Strategy Marketplace"
          subtitle="15 verified pre-built strategies ready to clone into your paper-trading Strategy Lab"
          badge={<StatusBadge label={`${prebuilt.length} Templates`} tone="accent" />}
          right={<PlannedBadge label="Community Publishing: V2 Phase 6" />}
        />
        {msg && (
          <div className="mt-3 p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {msg}
          </div>
        )}
      </SurfaceCard>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {prebuilt.map((p) => (
          <SurfaceCard key={p.id} className="flex flex-col justify-between space-y-3">
            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-sm font-semibold text-white flex items-center gap-1.5">
                  <BookMarked className="w-3.5 h-3.5 text-terminal-accent" />
                  {p.name}
                </span>
                <StatusBadge label={p.category || "Template"} />
              </div>
              <p className="text-xs text-[#8492a6] leading-relaxed">{p.description}</p>
            </div>
            <div className="flex items-center justify-between pt-3 border-t border-[#1e293b] text-xs">
              <span className="font-mono text-[#8492a6]">
                {p.config?.timeframe || "15m"} · SL {p.config?.sl_pct}% · TP {p.config?.tp_pct}%
              </span>
              <button
                type="button"
                disabled={busyId === p.id}
                onClick={() => handleClone(p)}
                className="px-3 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white font-semibold flex items-center gap-1"
              >
                <Copy className="w-3 h-3" />
                {busyId === p.id ? "Cloning..." : "Clone"}
              </button>
            </div>
          </SurfaceCard>
        ))}
      </div>
    </div>
  );
}
