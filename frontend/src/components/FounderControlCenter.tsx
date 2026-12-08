"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  ArrowLeft,
  Ban,
  CheckCircle2,
  Clock,
  Database,
  Eye,
  KeyRound,
  RefreshCw,
  Server,
  Shield,
  ShieldAlert,
  Ticket,
  Trash2,
  Users,
  Wifi,
} from "lucide-react";
import { api, getToken } from "@/lib/api";

type FounderTab = "overview" | "live_users" | "timeline" | "beta" | "health" | "audit";

export default function FounderControlCenter() {
  const [authorized, setAuthorized] = useState<boolean | null>(null);
  const [tab, setTab] = useState<FounderTab>("overview");
  const [overview, setOverview] = useState<any>(null);
  const [liveUsers, setLiveUsers] = useState<any[]>([]);
  const [timeline, setTimeline] = useState<any[]>([]);
  const [sysHealth, setSysHealth] = useState<any>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [access, setAccess] = useState<any>(null);
  const [betaDash, setBetaDash] = useState<any>(null);
  const [selectedUser, setSelectedUser] = useState<any>(null);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteUses, setInviteUses] = useState("1");
  const [maxBetaUsers, setMaxBetaUsers] = useState("50");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setAuthorized(false);
      setErr("Authentication required. Please sign in as an ADMIN first.");
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      const me = await api.me();
      if (!me.is_admin && me.role !== "ADMIN") {
        setAuthorized(false);
        setErr("403 Forbidden: ADMIN role required to access Founder Control Center.");
        return;
      }
      setAuthorized(true);
      const [ov, lu, tl, sh, al, ac, bd] = await Promise.all([
        api.getFounderOverview(),
        api.getFounderLiveUsers(),
        api.getFounderTimeline(),
        api.getFounderSystemHealth(),
        api.getFounderAuditLogs(),
        api.getBetaAdminAccess(),
        api.getBetaAdminDashboard(),
      ]);
      setOverview(ov);
      setLiveUsers(lu);
      setTimeline(tl);
      setSysHealth(sh);
      setAuditLogs(al);
      setAccess(ac);
      setBetaDash(bd);
      setMaxBetaUsers(String(ac.max_beta_users ?? 50));
    } catch (e: any) {
      setAuthorized(false);
      setErr(e.message || "Access denied");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const t = setInterval(() => {
      if (authorized) loadAll();
    }, 15000);
    return () => clearInterval(t);
  }, [loadAll, authorized]);

  const inspectUser = async (userId: string) => {
    setBusy(true);
    try {
      const detail = await api.getFounderUserDetail(userId);
      setSelectedUser(detail);
    } finally {
      setBusy(false);
    }
  };

  const handleUserStatus = async (userId: string, action: "approve" | "reject" | "suspend" | "reactivate") => {
    setBusy(true);
    try {
      await api.founderUpdateUserStatus(userId, action);
      await loadAll();
      if (selectedUser?.profile?.id === userId) {
        await inspectUser(userId);
      }
    } catch (e: any) {
      setErr(e.message || "Failed to update user status");
    } finally {
      setBusy(false);
    }
  };

  if (authorized === false) {
    return (
      <div className="min-h-screen bg-terminal-bg text-terminal-text flex items-center justify-center p-6">
        <div className="max-w-md w-full bg-terminal-panel border border-red-500/40 rounded-2xl p-6 text-center space-y-4">
          <ShieldAlert className="w-10 h-10 text-terminal-bear mx-auto" />
          <h1 className="text-lg font-bold text-white">Access Restricted</h1>
          <p className="text-xs text-terminal-muted">{err || "Only authorized ADMIN accounts can access the Founder Control Center."}</p>
          <Link
            href="/"
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-terminal-accent text-white text-xs font-bold"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Return to Trading Terminal
          </Link>
        </div>
      </div>
    );
  }

  if (authorized === null || !overview) {
    return (
      <div className="min-h-screen bg-terminal-bg text-terminal-muted flex items-center justify-center text-xs">
        Verifying ADMIN privileges &amp; loading Founder Control Center...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-terminal-bg text-terminal-text flex flex-col">
      {/* Founder Top Bar */}
      <header className="h-13 shrink-0 bg-terminal-panel border-b border-terminal-border px-4 py-2.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="p-1.5 rounded-lg bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title="Back to Terminal"
          >
            <ArrowLeft className="w-4 h-4" />
          </Link>
          <div className="flex items-center gap-2">
            <Shield className="w-5 h-5 text-terminal-accent" />
            <div>
              <h1 className="text-sm font-bold text-white leading-tight">ApexPaper Founder Control Center</h1>
              <div className="text-[10px] text-terminal-muted">Strict ADMIN Role · Paper Trading Operations &amp; Telemetry</div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <nav className="flex flex-wrap items-center gap-1">
            {(
              [
                { id: "overview", label: "Overview" },
                { id: "live_users", label: `Live Users (${overview.online_users})` },
                { id: "timeline", label: "Activity Timeline" },
                { id: "beta", label: "Beta & Feedback" },
                { id: "health", label: "System Health" },
                { id: "audit", label: "Audit Logs" },
              ] as { id: FounderTab; label: string }[]
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setTab(t.id);
                  setSelectedUser(null);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  tab === t.id ? "bg-terminal-accent text-white" : "bg-terminal-bg text-terminal-muted hover:text-white border border-terminal-border"
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>

          <button
            type="button"
            onClick={loadAll}
            disabled={busy}
            className="p-1.5 rounded-lg bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title="Refresh"
          >
            <RefreshCw className={`w-4 h-4 ${busy ? "animate-spin" : ""}`} />
          </button>
        </div>
      </header>

      <main className="flex-1 p-4 max-w-7xl w-full mx-auto space-y-4 text-xs">
        {err && (
          <div className="p-2.5 rounded-lg bg-red-500/10 border border-red-500/40 text-red-300">{err}</div>
        )}

        {/* Individual User Inspection View */}
        {selectedUser ? (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 bg-terminal-panel border border-terminal-border rounded-xl p-3">
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setSelectedUser(null)}
                  className="px-2.5 py-1 rounded bg-terminal-bg border border-terminal-border text-white"
                >
                  ← Back
                </button>
                <div>
                  <div className="font-bold text-sm text-white">
                    {selectedUser.profile.username} ({selectedUser.profile.email})
                  </div>
                  <div className="text-[10px] font-mono text-amber-400">
                    {selectedUser.data_classification} · Role: {selectedUser.profile.role} · Beta: {selectedUser.profile.beta_status}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => handleUserStatus(selectedUser.profile.id, "approve")}
                  className="px-2.5 py-1 rounded bg-emerald-500/20 text-emerald-300 font-semibold"
                >
                  Approve
                </button>
                <button
                  type="button"
                  onClick={() => handleUserStatus(selectedUser.profile.id, "suspend")}
                  className="px-2.5 py-1 rounded bg-red-500/20 text-red-300 font-semibold"
                >
                  Suspend
                </button>
                <button
                  type="button"
                  onClick={() => handleUserStatus(selectedUser.profile.id, "reactivate")}
                  className="px-2.5 py-1 rounded bg-sky-500/20 text-sky-300 font-semibold"
                >
                  Reactivate
                </button>
              </div>
            </div>

            <div className="grid md:grid-cols-3 gap-3">
              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white">Virtual Paper Accounts</div>
                {selectedUser.accounts.map((a: any) => (
                  <div key={a.id} className="bg-terminal-bg p-2 rounded border border-terminal-border/60 font-mono text-[11px]">
                    <div className="text-white font-semibold">{a.name}</div>
                    <div>Virtual Balance: <b>${a.balance_virtual_usd.toLocaleString()}</b></div>
                    <div>Realized P&amp;L: <b className={a.realized_pnl_virtual_usd >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>${a.realized_pnl_virtual_usd}</b></div>
                  </div>
                ))}
              </div>

              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white">Strategies ({selectedUser.strategies.length}) &amp; Bots ({selectedUser.bots.length})</div>
                {selectedUser.bots.map((b: any) => (
                  <div key={b.id} className="bg-terminal-bg p-2 rounded border border-terminal-border/60 font-mono text-[11px] flex justify-between">
                    <span className="text-white">{b.name} ({b.timeframe})</span>
                    <span className="text-terminal-accent">{b.status}</span>
                  </div>
                ))}
                <div className="text-[11px] text-terminal-muted">Backtests Run: <b className="text-white">{selectedUser.backtests.length}</b></div>
              </div>

              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white">Open Positions ({selectedUser.open_positions.length}) &amp; Feedback ({selectedUser.feedback.length})</div>
                {selectedUser.open_positions.map((p: any) => (
                  <div key={p.id} className="bg-terminal-bg p-2 rounded border border-terminal-border/60 font-mono text-[11px]">
                    {p.symbol} {p.side} {p.quantity} @ {p.avg_entry_price} ({p.leverage}x)
                  </div>
                ))}
                {selectedUser.feedback.map((f: any) => (
                  <div key={f.id} className="bg-terminal-bg p-2 rounded border border-terminal-border/60 text-[11px]">
                    <b>[{f.category}]</b> {f.message}
                  </div>
                ))}
              </div>
            </div>

            <div className="grid md:grid-cols-2 gap-3">
              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white">Recent Paper Orders ({selectedUser.orders.length}) &amp; Trades ({selectedUser.trades.length})</div>
                <div className="max-h-56 overflow-y-auto space-y-1 font-mono text-[11px]">
                  {selectedUser.trades.map((t: any) => (
                    <div key={t.id} className="flex justify-between bg-terminal-bg px-2 py-1 rounded">
                      <span>{t.symbol} {t.side} {t.quantity}</span>
                      <span className={t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>${t.net_pnl} ({t.close_reason})</span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white">User Feature Usage ({selectedUser.feature_usage.length})</div>
                <div className="max-h-56 overflow-y-auto space-y-1 font-mono text-[11px]">
                  {selectedUser.feature_usage.map((e: any, i: number) => (
                    <div key={i} className="flex justify-between bg-terminal-bg px-2 py-1 rounded">
                      <span className="text-white">{e.event_name}</span>
                      <span className="text-terminal-muted">{new Date(e.created_at).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        ) : (
          <>
            {tab === "overview" && (
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
                {[
                  { label: "Total Registered Users", v: overview.total_registered_users },
                  { label: "Online Users (Active <2m)", v: overview.online_users },
                  { label: "Daily Active (DAU)", v: overview.dau },
                  { label: "Weekly Active (WAU)", v: overview.wau },
                  { label: "Monthly Active (MAU)", v: overview.mau },
                  { label: "New Signups (24h / 7d)", v: `${overview.new_registrations_24h} / ${overview.new_registrations_7d}` },
                  { label: "Total Paper Trades", v: overview.total_paper_trades },
                  { label: "Active Bots", v: overview.active_bots },
                  { label: "Total Backtests", v: overview.total_backtests },
                  { label: "Platform Errors", v: overview.platform_errors },
                ].map((k) => (
                  <div key={k.label} className="bg-terminal-panel border border-terminal-border rounded-xl p-3.5">
                    <div className="text-[10px] text-terminal-muted uppercase">{k.label}</div>
                    <div className="text-lg font-bold font-mono text-white mt-1">{k.v}</div>
                  </div>
                ))}
              </div>
            )}

            {tab === "live_users" && (
              <div className="bg-terminal-panel border border-terminal-border rounded-xl overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60">
                    <tr>
                      <th className="text-left px-3 py-2.5">Status</th>
                      <th className="text-left px-3 py-2.5">User</th>
                      <th className="text-left px-2 py-2.5">Role / Beta</th>
                      <th className="text-left px-2 py-2.5">Page</th>
                      <th className="text-left px-2 py-2.5">Last Action</th>
                      <th className="text-left px-2 py-2.5">Last Activity</th>
                      <th className="text-right px-3 py-2.5">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border/40">
                    {liveUsers.map((u) => (
                      <tr key={u.user_id} className="hover:bg-terminal-card/40">
                        <td className="px-3 py-2">
                          <span className={`inline-flex items-center gap-1.5 font-mono text-[10px] font-bold ${u.online ? "text-terminal-bull" : "text-terminal-muted"}`}>
                            <span className={`w-2 h-2 rounded-full ${u.online ? "bg-terminal-bull" : "bg-slate-600"}`} />
                            {u.online ? "ONLINE" : "OFFLINE"}
                          </span>
                        </td>
                        <td className="px-3 py-2">
                          <div className="font-bold text-white">{u.username}</div>
                          <div className="text-[10px] font-mono text-terminal-muted">{u.user_id.slice(0, 8)} · {new Date(u.created_at).toLocaleDateString()}</div>
                        </td>
                        <td className="px-2 py-2 font-mono text-[11px]">
                          {u.role} · <span className="text-terminal-accent">{u.beta_status}</span>
                        </td>
                        <td className="px-2 py-2 font-mono text-[11px]">{u.current_page || "—"}</td>
                        <td className="px-2 py-2 font-mono text-[11px] text-terminal-muted">{u.last_action || "—"}</td>
                        <td className="px-2 py-2 font-mono text-[11px] text-terminal-muted">
                          {u.last_activity ? new Date(u.last_activity).toLocaleTimeString() : "—"}
                        </td>
                        <td className="px-3 py-2 text-right space-x-1">
                          <button
                            type="button"
                            onClick={() => inspectUser(u.user_id)}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-white hover:border-terminal-accent"
                          >
                            <Eye className="w-3 h-3" /> Inspect
                          </button>
                          {u.is_active ? (
                            <button
                              type="button"
                              onClick={() => handleUserStatus(u.user_id, "suspend")}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-red-500/15 text-red-300"
                            >
                              <Ban className="w-3 h-3" /> Suspend
                            </button>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleUserStatus(u.user_id, "reactivate")}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-emerald-500/15 text-emerald-300"
                            >
                              <CheckCircle2 className="w-3 h-3" /> Reactivate
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {tab === "timeline" && (
              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white flex items-center gap-1.5">
                  <Clock className="w-4 h-4 text-terminal-accent" />
                  <span>User Activity Timeline ({timeline.length})</span>
                </div>
                <div className="max-h-[540px] overflow-y-auto divide-y divide-terminal-border/40 font-mono text-[11px]">
                  {timeline.map((ev) => (
                    <div key={ev.id} className="py-2 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <b className="text-white mr-2">{ev.username}</b>
                        <span className="px-1.5 py-0.5 rounded bg-terminal-accent/15 text-terminal-accent mr-2">{ev.event_name}</span>
                        {ev.object_id && <span className="text-terminal-muted">obj={ev.object_id}</span>}
                      </div>
                      <span className="text-terminal-muted">{new Date(ev.created_at).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {tab === "beta" && access && (
              <div className="space-y-4">
                <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-bold text-white flex items-center gap-1.5">
                      <KeyRound className="w-4 h-4 text-terminal-accent" />
                      <span>Beta Invitations &amp; Access Control</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="number"
                        value={maxBetaUsers}
                        onChange={(e) => setMaxBetaUsers(e.target.value)}
                        className="w-16 px-2 py-1 rounded bg-terminal-bg border border-terminal-border font-mono text-white"
                      />
                      <button
                        type="button"
                        onClick={async () => {
                          await api.updateBetaAdminAccess({
                            invite_only_enabled: !access.invite_only_enabled,
                            max_beta_users: Number(maxBetaUsers) || 50,
                          });
                          await loadAll();
                        }}
                        className={`px-3 py-1 rounded-lg font-bold ${
                          access.invite_only_enabled ? "bg-amber-500/20 text-amber-300" : "bg-emerald-500/20 text-emerald-300"
                        }`}
                      >
                        {access.invite_only_enabled ? "Invite-Only: ON" : "Invite-Only: OFF"}
                      </button>
                    </div>
                  </div>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      await api.createBetaInvite({
                        email: inviteEmail.trim() || undefined,
                        max_uses: Number(inviteUses) || 1,
                      });
                      setInviteEmail("");
                      await loadAll();
                    }}
                    className="flex flex-wrap gap-2"
                  >
                    <input
                      type="text"
                      value={inviteEmail}
                      onChange={(e) => setInviteEmail(e.target.value)}
                      placeholder="Optional email"
                      className="flex-1 min-w-[180px] px-2.5 py-1.5 rounded bg-terminal-bg border border-terminal-border text-white"
                    />
                    <input
                      type="number"
                      min="1"
                      value={inviteUses}
                      onChange={(e) => setInviteUses(e.target.value)}
                      className="w-16 px-2 py-1.5 rounded bg-terminal-bg border border-terminal-border font-mono text-white"
                    />
                    <button type="submit" className="px-3 py-1.5 rounded bg-terminal-accent text-white font-bold inline-flex items-center gap-1">
                      <Ticket className="w-3.5 h-3.5" /> Create Invite
                    </button>
                  </form>
                  <div className="grid sm:grid-cols-3 gap-2">
                    {access.invites?.map((inv: any) => (
                      <div key={inv.id} className="bg-terminal-bg border border-terminal-border rounded p-2 flex justify-between items-center font-mono text-[11px]">
                        <div>
                          <div className="text-white font-bold">{inv.code}</div>
                          <div className="text-[10px] text-terminal-muted">{inv.uses_count}/{inv.max_uses} · {inv.is_active ? "ACTIVE" : "REVOKED"}</div>
                        </div>
                        {inv.is_active && (
                          <button type="button" onClick={() => api.revokeBetaInvite(inv.id).then(loadAll)} className="text-terminal-muted hover:text-terminal-bear">
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                  <div className="font-bold text-white">Beta Feedback &amp; Bug Reports ({betaDash?.recent_feedback?.length || 0})</div>
                  {betaDash?.recent_feedback?.map((f: any) => (
                    <div key={f.id} className="bg-terminal-bg border border-terminal-border rounded p-2.5 space-y-1">
                      <div className="flex justify-between font-mono text-[10px]">
                        <span className="text-terminal-accent font-bold uppercase">{f.category} {f.rating ? `· ★${f.rating}` : ""}</span>
                        <span className="text-terminal-muted">{new Date(f.created_at).toLocaleString()}</span>
                      </div>
                      <div className="text-white">{f.message}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {tab === "health" && sysHealth && (
              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 font-mono">
                <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3.5 space-y-1">
                  <div className="text-terminal-muted flex items-center gap-1.5"><Server className="w-3.5 h-3.5 text-terminal-accent" /> Backend</div>
                  <div className="text-sm font-bold text-terminal-bull uppercase">{sysHealth.backend_status} ({sysHealth.environment})</div>
                </div>
                <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3.5 space-y-1">
                  <div className="text-terminal-muted flex items-center gap-1.5"><Database className="w-3.5 h-3.5 text-terminal-accent" /> Database</div>
                  <div className={`text-sm font-bold ${sysHealth.database_connected ? "text-terminal-bull" : "text-terminal-bear"}`}>
                    {sysHealth.database_connected ? `CONNECTED (${sysHealth.database_dialect})` : "DISCONNECTED"}
                  </div>
                </div>
                <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3.5 space-y-1">
                  <div className="text-terminal-muted flex items-center gap-1.5"><Wifi className="w-3.5 h-3.5 text-terminal-accent" /> WebSockets</div>
                  <div className="text-sm font-bold text-white">
                    {sysHealth.websocket?.total_connections} total ({sysHealth.websocket?.authenticated_users} auth)
                  </div>
                </div>
                <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3.5 space-y-1">
                  <div className="text-terminal-muted flex items-center gap-1.5"><Activity className="w-3.5 h-3.5 text-terminal-accent" /> Workers &amp; Feed</div>
                  <div className="text-xs text-white">
                    Feed: <b>{sysHealth.market_data?.provider}</b> ({sysHealth.market_data?.is_live ? "LIVE" : "FALLBACK"})
                    <br />
                    Bots Loop: <b>{String(sysHealth.background_workers?.bot_runner_running)}</b>
                  </div>
                </div>
              </div>
            )}

            {tab === "audit" && (
              <div className="bg-terminal-panel border border-terminal-border rounded-xl p-3 space-y-2">
                <div className="font-bold text-white">Admin Action Audit Logs ({auditLogs.length})</div>
                <div className="max-h-[540px] overflow-y-auto divide-y divide-terminal-border/40 font-mono text-[11px]">
                  {auditLogs.map((l) => (
                    <div key={l.id} className="py-2 flex flex-wrap justify-between gap-2">
                      <div>
                        <b className="text-white mr-2">{l.admin_username}</b>
                        <span className="px-1.5 py-0.5 rounded bg-purple-500/20 text-purple-300 mr-2">{l.action}</span>
                        <span className="text-terminal-muted">{l.target_type}:{l.target_id} — {l.detail}</span>
                      </div>
                      <span className="text-terminal-muted">{new Date(l.created_at).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
