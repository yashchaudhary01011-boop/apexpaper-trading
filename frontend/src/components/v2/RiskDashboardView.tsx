"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { TradingAccount } from "@/types/trading";
import { SectionHeader, StatTile, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  activeAccount: TradingAccount;
}

export default function RiskDashboardView({ activeAccount }: Props) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadRisk = useCallback(async () => {
    try {
      const res = await api.getRiskDashboard(activeAccount.id);
      setData(res);
      setErr(null);
    } catch (e: any) {
      setErr(e?.message || "Failed to load risk intelligence");
    } finally {
      setLoading(false);
    }
  }, [activeAccount.id]);

  useEffect(() => {
    loadRisk();
    const timer = setInterval(loadRisk, 10000);
    return () => clearInterval(timer);
  }, [loadRisk]);

  const handleKillSwitch = async () => {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      const res = await api.triggerPortfolioKillSwitch(activeAccount.id);
      setMsg(`Emergency Kill Switch triggered: ${res.accounts_halted} account(s) halted, ${res.bots_stopped} bot(s) stopped.`);
      await loadRisk();
    } catch (e: any) {
      setErr(e?.message || "Kill switch failed");
    } finally {
      setBusy(false);
    }
  };

  const handleResume = async () => {
    setBusy(true);
    setMsg(null);
    setErr(null);
    try {
      await api.resumeRiskAccount(activeAccount.id);
      setMsg("Account trading resumed cleanly.");
      await loadRisk();
    } catch (e: any) {
      setErr(e?.message || "Cannot resume account");
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="p-6 text-xs text-[#8492a6] flex items-center gap-2">
        <RefreshCw className="w-4 h-4 animate-spin" /> Loading Portfolio Risk Intelligence...
      </div>
    );
  }

  const riskLevel = data?.risk_level || "LOW";
  const riskTone =
    riskLevel === "CRITICAL" ? "bear" : riskLevel === "ELEVATED" ? "warn" : riskLevel === "MODERATE" ? "accent" : "bull";

  return (
    <div className="space-y-4">
      <SurfaceCard>
        <SectionHeader
          title="Portfolio Risk Intelligence"
          subtitle={`Account: ${activeAccount.name} · Deterministic server-side risk enforcement (PAPER_TRADING)`}
          badge={<StatusBadge label={`RISK: ${riskLevel} (${data?.risk_score ?? 0}/100)`} tone={riskTone} />}
          right={
            <div className="flex flex-wrap items-center gap-2">
              {data?.is_trading_halted && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleResume}
                  className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold flex items-center gap-1.5"
                >
                  <ShieldCheck className="w-3.5 h-3.5" /> Resume Account
                </button>
              )}
              <button
                type="button"
                disabled={busy}
                onClick={handleKillSwitch}
                className="px-3 py-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-300 text-xs font-semibold flex items-center gap-1.5"
              >
                <ShieldAlert className="w-3.5 h-3.5" /> Portfolio Kill Switch
              </button>
            </div>
          }
        />

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mt-4">
          <StatTile label="Combined Exposure" value={`$${Number(data?.total_exposure_usd ?? 0).toLocaleString()}`} />
          <StatTile label="Capital Utilization" value={`${data?.capital_utilization_pct ?? 0}%`} tone={(data?.capital_utilization_pct ?? 0) >= 70 ? "warn" : "neutral"} />
          <StatTile label="Gross Leverage" value={`${data?.gross_leverage ?? 0}x`} />
          <StatTile label="Drawdown / Max" value={`${data?.drawdown_pct ?? 0}% / ${data?.max_drawdown_pct ?? 20}%`} tone={(data?.drawdown_pct ?? 0) > 10 ? "bear" : "neutral"} />
          <StatTile label="Daily P&L / Cap" value={`${data?.daily_pnl_pct ?? 0}% / -${data?.daily_loss_limit_pct ?? 5}%`} tone={(data?.daily_pnl_pct ?? 0) < 0 ? "bear" : "bull"} />
        </div>

        {err && <div className="mt-3 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">{err}</div>}
        {msg && (
          <div className="mt-3 p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" /> {msg}
          </div>
        )}
      </SurfaceCard>

      {/* Alerts & Correlation Concentration */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SurfaceCard className="space-y-2.5 text-xs">
          <SectionHeader title="Real-Time Risk Alerts" />
          {!data?.alerts?.length ? (
            <div className="text-emerald-300 py-2">✓ All portfolio exposure, drawdown, and concentration thresholds are healthy.</div>
          ) : (
            data.alerts.map((a: any, i: number) => (
              <div key={i} className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-200 flex items-center gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400" />
                <span>
                  <strong>[{a.severity}]</strong> {a.message}
                </span>
              </div>
            ))
          )}
        </SurfaceCard>

        <SurfaceCard className="space-y-2.5 text-xs">
          <SectionHeader title="Correlation Group Exposure" />
          {!data?.correlation_groups?.length ? (
            <div className="text-[#8492a6] py-2">No open correlated positions.</div>
          ) : (
            <div className="space-y-1.5 font-mono">
              {data.correlation_groups.map((g: any) => (
                <div key={g.group} className="p-2 rounded bg-[#141b29] border border-[#1e293b] flex items-center justify-between">
                  <span className="text-white">{g.group} ({g.positions})</span>
                  <span className="text-[#cbd5e1]">${g.notional_usd.toLocaleString()} ({g.pct_of_equity}%)</span>
                </div>
              ))}
            </div>
          )}
        </SurfaceCard>
      </div>

      {/* Bot-Wise Contribution & Persisted Risk Events */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <SurfaceCard className="space-y-2.5 text-xs">
          <SectionHeader title="Bot-Wise Risk & P&L Contribution" />
          {!data?.bot_contributions?.length ? (
            <div className="text-[#8492a6] py-2">No bots configured yet.</div>
          ) : (
            <div className="space-y-1.5 font-mono max-h-60 overflow-y-auto">
              {data.bot_contributions.map((b: any) => (
                <div key={b.bot_id} className="p-2 rounded bg-[#141b29] border border-[#1e293b] flex items-center justify-between">
                  <div>
                    <span className="text-white font-sans font-semibold">{b.name}</span>{" "}
                    <span className="text-[#8492a6]">({b.status} · {b.timeframe})</span>
                    <div className="text-[10px] text-[#8492a6]">Alloc: ${Number(b.capital_allocation).toLocaleString()} · Trades: {b.trades_count}</div>
                  </div>
                  <span className={b.net_pnl >= 0 ? "text-emerald-400 font-semibold" : "text-red-400 font-semibold"}>
                    {b.net_pnl >= 0 ? "+" : ""}${b.net_pnl}
                  </span>
                </div>
              ))}
            </div>
          )}
        </SurfaceCard>

        <SurfaceCard className="space-y-2.5 text-xs">
          <SectionHeader title="Persisted Risk Events Audit Log" />
          {!data?.risk_events?.length ? (
            <div className="text-[#8492a6] py-2">No risk events recorded yet.</div>
          ) : (
            <div className="space-y-1.5 max-h-60 overflow-y-auto">
              {data.risk_events.map((ev: any) => (
                <div key={ev.id} className="p-2 rounded bg-[#141b29] border border-[#1e293b] text-[11px]">
                  <div className="flex items-center justify-between font-mono">
                    <span className={ev.severity === "CRITICAL" ? "text-red-400 font-semibold" : "text-amber-300 font-semibold"}>
                      {ev.event_type}
                    </span>
                    <span className="text-[#64748b]">{ev.created_at ? new Date(ev.created_at).toLocaleString() : ""}</span>
                  </div>
                  <div className="text-[#cbd5e1] mt-0.5">{ev.message}</div>
                </div>
              ))}
            </div>
          )}
        </SurfaceCard>
      </div>
    </div>
  );
}
