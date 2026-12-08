"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, KeyRound, RefreshCw, Shield, Ticket, Trash2, Users } from "lucide-react";
import { api } from "@/lib/api";

export default function BetaAdminView() {
  const [dash, setDash] = useState<any>(null);
  const [access, setAccess] = useState<any>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteUses, setInviteUses] = useState("1");
  const [maxBetaUsers, setMaxBetaUsers] = useState("50");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      const [d, a] = await Promise.all([api.getBetaAdminDashboard(), api.getBetaAdminAccess()]);
      setDash(d);
      setAccess(a);
      setMaxBetaUsers(String(a.max_beta_users ?? 50));
    } catch (e: any) {
      setError(e.message || "Admin access required");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleToggleInviteOnly = async () => {
    if (!access) return;
    setBusy(true);
    try {
      await api.updateBetaAdminAccess({
        invite_only_enabled: !access.invite_only_enabled,
        max_beta_users: Number(maxBetaUsers) || 50,
      });
      await load();
    } finally {
      setBusy(false);
    }
  };

  const handleCreateInvite = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.createBetaInvite({
        email: inviteEmail.trim() || undefined,
        max_uses: Number(inviteUses) || 1,
      });
      setInviteEmail("");
      await load();
    } finally {
      setBusy(false);
    }
  };

  if (error) {
    return (
      <div className="p-6 text-center text-xs text-terminal-bear">
        <Shield className="w-8 h-8 mx-auto mb-2 opacity-70" />
        <div>{error}</div>
      </div>
    );
  }

  if (!dash) {
    return <div className="p-6 text-center text-xs text-terminal-muted">Loading Beta Admin Dashboard...</div>;
  }

  return (
    <div className="h-full overflow-y-auto p-3 sm:p-4 space-y-4 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 bg-terminal-panel border border-terminal-border rounded-xl p-3">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-terminal-accent" />
          <div>
            <h2 className="text-sm font-bold text-white">Closed Beta Admin Dashboard</h2>
            <p className="text-[11px] text-terminal-muted">
              Aggregate User Analytics · Reliability Alerts · Feedback · Invite Controls
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={load}
          disabled={busy}
          className="px-3 py-1.5 rounded-lg bg-terminal-bg border border-terminal-border text-white hover:border-terminal-accent inline-flex items-center gap-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busy ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Critical Alerts */}
      {dash.alerts?.length > 0 && (
        <div className="space-y-1.5">
          {dash.alerts.map((al: any, i: number) => (
            <div
              key={i}
              className={`p-2.5 rounded-lg border flex items-center gap-2 ${
                al.severity === "critical"
                  ? "bg-red-500/10 border-red-500/40 text-red-300"
                  : "bg-amber-500/10 border-amber-500/40 text-amber-300"
              }`}
            >
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <div>
                <b className="mr-1.5">{al.title}:</b>
                <span>{al.detail}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Top User & Conversion KPIs */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
        {[
          { label: "Total Users", v: dash.total_registered_users },
          { label: "Active Users", v: dash.active_users },
          { label: "DAU (24h)", v: dash.dau },
          { label: "WAU (7d)", v: dash.wau },
          { label: "First-Trade Conv.", v: `${dash.first_trade_conversion_pct}%` },
          { label: "Bot Creation Conv.", v: `${dash.bot_creation_conversion_pct}%` },
        ].map((k) => (
          <div key={k.label} className="bg-terminal-panel border border-terminal-border rounded-xl p-3">
            <div className="text-[10px] text-terminal-muted uppercase">{k.label}</div>
            <div className="text-base font-bold font-mono text-white mt-0.5">{k.v}</div>
          </div>
        ))}
      </div>

      {/* Retention + Reliability */}
      <div className="grid lg:grid-cols-2 gap-3">
        <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2.5">
          <div className="font-bold text-white flex items-center gap-1.5">
            <Users className="w-4 h-4 text-terminal-accent" />
            <span>Retention &amp; Milestone Funnel</span>
          </div>
          <div className="grid grid-cols-3 gap-2 font-mono text-center">
            <div className="bg-terminal-bg border border-terminal-border rounded-lg p-2">
              <div className="text-[10px] text-terminal-muted">Day 1 Return</div>
              <div className="font-bold text-white">{dash.retention?.day_1_users ?? 0}</div>
            </div>
            <div className="bg-terminal-bg border border-terminal-border rounded-lg p-2">
              <div className="text-[10px] text-terminal-muted">Day 7 Return</div>
              <div className="font-bold text-white">{dash.retention?.day_7_users ?? 0}</div>
            </div>
            <div className="bg-terminal-bg border border-terminal-border rounded-lg p-2">
              <div className="text-[10px] text-terminal-muted">Day 14 Return</div>
              <div className="font-bold text-white">{dash.retention?.day_14_users ?? 0}</div>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-1.5 font-mono text-[11px] max-h-40 overflow-y-auto">
            {Object.entries(dash.funnel || {}).map(([ev, cnt]: [string, any]) => (
              <div key={ev} className="flex justify-between bg-terminal-bg px-2 py-1 rounded border border-terminal-border/60">
                <span className="text-terminal-muted truncate">{ev}</span>
                <b className="text-white ml-2">{cnt}</b>
              </div>
            ))}
          </div>
        </div>

        <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2.5">
          <div className="font-bold text-white">Reliability &amp; Market Data Freshness</div>
          <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
            <div className="bg-terminal-bg p-2 rounded border border-terminal-border/60">
              <div className="text-[9px] text-terminal-muted">Avg Resp</div>
              <div className="font-bold text-white">{dash.reliability?.avg_response_ms} ms</div>
            </div>
            <div className="bg-terminal-bg p-2 rounded border border-terminal-border/60">
              <div className="text-[9px] text-terminal-muted">API 5xx</div>
              <div className="font-bold text-terminal-bear">{dash.reliability?.api_failures}</div>
            </div>
            <div className="bg-terminal-bg p-2 rounded border border-terminal-border/60">
              <div className="text-[9px] text-terminal-muted">WS Drops</div>
              <div className="font-bold text-amber-400">{dash.reliability?.ws_disconnects}</div>
            </div>
            <div className="bg-terminal-bg p-2 rounded border border-terminal-border/60">
              <div className="text-[9px] text-terminal-muted">Failed Orders</div>
              <div className="font-bold text-amber-400">{dash.reliability?.failed_orders}</div>
            </div>
            <div className="bg-terminal-bg p-2 rounded border border-terminal-border/60">
              <div className="text-[9px] text-terminal-muted">Bot Errors</div>
              <div className="font-bold text-terminal-bear">{dash.reliability?.bot_errors}</div>
            </div>
            <div className="bg-terminal-bg p-2 rounded border border-terminal-border/60">
              <div className="text-[9px] text-terminal-muted">Backtest Err</div>
              <div className="font-bold text-terminal-bear">{dash.reliability?.backtest_failures}</div>
            </div>
          </div>
          <div className="text-[11px] font-mono bg-terminal-bg p-2 rounded border border-terminal-border/60">
            Provider: <b className="text-white">{dash.reliability?.market_data_provider}</b> · Live:{" "}
            <b className={dash.reliability?.market_data_live ? "text-terminal-bull" : "text-terminal-bear"}>
              {String(dash.reliability?.market_data_live)}
            </b>{" "}
            · Stale/Disconn: <b>{dash.reliability?.stale_or_disconnected}</b>
          </div>
          {dash.most_used_features?.length > 0 && (
            <div className="text-[11px]">
              <div className="text-terminal-muted mb-1">Most-Used Features:</div>
              <div className="flex flex-wrap gap-1.5">
                {dash.most_used_features.map((f: any) => (
                  <span key={f.feature} className="px-2 py-0.5 rounded bg-terminal-bg border border-terminal-border font-mono">
                    {f.feature}: <b>{f.count}</b>
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Beta Access & Invite Control */}
      {access && (
        <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-bold text-white flex items-center gap-1.5">
              <KeyRound className="w-4 h-4 text-terminal-accent" />
              <span>Beta Access &amp; Invitations</span>
            </div>
            <div className="flex items-center gap-2">
              <input
                type="number"
                value={maxBetaUsers}
                onChange={(e) => setMaxBetaUsers(e.target.value)}
                className="w-16 px-2 py-1 rounded bg-terminal-bg border border-terminal-border font-mono text-white"
                title="Max Beta Users"
              />
              <button
                type="button"
                onClick={handleToggleInviteOnly}
                className={`px-3 py-1 rounded-lg font-bold text-xs ${
                  access.invite_only_enabled
                    ? "bg-amber-500/20 border border-amber-500/40 text-amber-300"
                    : "bg-emerald-500/20 border border-emerald-500/40 text-emerald-300"
                }`}
              >
                {access.invite_only_enabled ? "Invite-Only: ON (Click to Open)" : "Invite-Only: OFF (Click to Lock)"}
              </button>
            </div>
          </div>

          <form onSubmit={handleCreateInvite} className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={inviteEmail}
              onChange={(e) => setInviteEmail(e.target.value)}
              placeholder="Optional trader email (blank = open code)"
              className="flex-1 min-w-[200px] px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
            />
            <input
              type="number"
              min="1"
              max="100"
              value={inviteUses}
              onChange={(e) => setInviteUses(e.target.value)}
              className="w-16 px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white"
              title="Max uses"
            />
            <button
              type="submit"
              className="px-3 py-1.5 rounded-lg bg-terminal-accent text-white font-bold inline-flex items-center gap-1"
            >
              <Ticket className="w-3.5 h-3.5" /> Generate Invite
            </button>
          </form>

          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {access.invites?.map((inv: any) => (
              <div key={inv.id} className="bg-terminal-bg border border-terminal-border rounded-lg p-2 flex items-center justify-between gap-2 font-mono text-[11px]">
                <div className="min-w-0">
                  <div className="font-bold text-white">{inv.code}</div>
                  <div className="text-[10px] text-terminal-muted truncate">
                    {inv.email || "Any email"} · {inv.uses_count}/{inv.max_uses} · {inv.is_active ? "ACTIVE" : "REVOKED"}
                  </div>
                </div>
                {inv.is_active && (
                  <button
                    type="button"
                    onClick={() => api.revokeBetaInvite(inv.id).then(load)}
                    className="p-1 text-terminal-muted hover:text-terminal-bear"
                    title="Revoke Invite"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Feedback Inbox */}
      <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
        <div className="font-bold text-white">Beta Feedback &amp; Bug Reports ({dash.recent_feedback?.length || 0})</div>
        {dash.recent_feedback?.length === 0 ? (
          <div className="text-terminal-muted py-4 text-center">No feedback submitted yet.</div>
        ) : (
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {dash.recent_feedback.map((f: any) => (
              <div key={f.id} className="bg-terminal-bg border border-terminal-border rounded-lg p-2.5 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 rounded bg-terminal-accent/20 text-terminal-accent font-bold uppercase text-[10px]">
                      {f.category}
                    </span>
                    {f.rating && <span className="text-amber-400 font-mono">★ {f.rating}/5</span>}
                    <span className="text-[10px] text-terminal-muted font-mono">{f.page}</span>
                  </div>
                  <span className="text-[10px] text-terminal-muted font-mono">
                    {new Date(f.created_at).toLocaleString()}
                  </span>
                </div>
                <div className="text-white">{f.message}</div>
                <div className="text-[10px] text-terminal-muted font-mono">{f.device}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
