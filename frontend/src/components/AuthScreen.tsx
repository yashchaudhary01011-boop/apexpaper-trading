"use client";

import React, { useEffect, useState } from "react";
import { Activity, ShieldCheck, Zap, ArrowRight } from "lucide-react";
import { api, setToken } from "@/lib/api";
import { User } from "@/types/trading";

interface Props {
  onAuthenticated: (user: User) => void;
}

export default function AuthScreen({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [betaStatus, setBetaStatus] = useState<{ invite_only_enabled: boolean; spots_remaining: number } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getBetaAccessStatus().then(setBetaStatus).catch(() => {});
  }, []);

  const handleDemo = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.demoLogin();
      setToken(res.access_token);
      onAuthenticated(res.user);
    } catch (e: any) {
      setError(e.message || "Demo login failed");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res =
        mode === "login"
          ? await api.login(username || email, password)
          : await api.register(email, username, password, inviteCode);
      setToken(res.access_token);
      onAuthenticated(res.user);
    } catch (e: any) {
      setError(e.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-terminal-bg flex items-center justify-center p-3 sm:p-4">
      <div className="w-full max-w-4xl grid md:grid-cols-2 bg-terminal-panel border border-terminal-border rounded-xl overflow-hidden shadow-2xl">
        {/* Left on Desktop / Second on Mobile: Platform Pitch */}
        <div className="order-2 md:order-1 p-5 sm:p-8 bg-gradient-to-br from-[#111827] via-[#0F172A] to-[#0B0E14] flex flex-col justify-between border-t md:border-t-0 md:border-r border-terminal-border">
          <div>
            <div className="flex items-center gap-2.5 mb-6">
              <div className="w-9 h-9 rounded-lg bg-terminal-accent/20 border border-terminal-accent/40 flex items-center justify-center">
                <Activity className="w-5 h-5 text-terminal-accent" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight text-white">ApexPaper</h1>
                <span className="text-[10px] uppercase tracking-widest text-terminal-accent font-semibold">
                  Paper Trading Terminal
                </span>
              </div>
            </div>

            <h2 className="text-2xl font-bold text-white leading-snug mb-3">
              Trade Live Markets.
              <br />
              <span className="text-terminal-accent">Zero Real-Money Risk.</span>
            </h2>
            <p className="text-sm text-terminal-muted leading-relaxed mb-6">
              Synchronized with real-time cryptocurrency WebSocket feeds and powered by a
              server-side execution engine simulating spread, slippage, latency, partial fills,
              margin, and risk rules.
            </p>

            <div className="space-y-3 text-xs text-terminal-text">
              <div className="flex items-center gap-2.5">
                <Zap className="w-4 h-4 text-terminal-bull shrink-0" />
                <span>Live Crypto WebSockets + NSE/BSE, MCX Futures &amp; Forex</span>
              </div>
              <div className="flex items-center gap-2.5">
                <ShieldCheck className="w-4 h-4 text-terminal-accent shrink-0" />
                <span>ApexPilot AI: Hinglish Strategy Builder, Backtester &amp; Bots</span>
              </div>
              <div className="flex items-center gap-2.5">
                <Activity className="w-4 h-4 text-terminal-warn shrink-0" />
                <span>Full Analytics, R-Multiple Journal &amp; Drawdown Protection</span>
              </div>
            </div>

            <div className="mt-6 flex flex-wrap gap-1.5 text-[10px] font-mono">
              {["BTC-USD LIVE", "GOLD-MCX INR", "NIFTY50", "EUR-USD", "15 AI BOTS"].map((tag) => (
                <span
                  key={tag}
                  className="px-2 py-1 rounded bg-terminal-bg/80 border border-terminal-border text-terminal-muted"
                >
                  {tag}
                </span>
              ))}
            </div>
          </div>

          <div className="mt-8 pt-4 border-t border-terminal-border/60 text-[11px] text-terminal-muted">
            Strictly a paper-trading simulator. No real funds or broker execution.
          </div>
        </div>

        {/* Right on Desktop / First on Mobile: Auth Form */}
        <div className="order-1 md:order-2 p-5 sm:p-8 flex flex-col justify-center">
          <div className="flex md:hidden items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-terminal-accent/20 border border-terminal-accent/40 flex items-center justify-center">
                <Activity className="w-4 h-4 text-terminal-accent" />
              </div>
              <span className="font-bold text-base text-white">ApexPaper</span>
            </div>
            <span className="text-[10px] px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-400 font-semibold">
              SIMULATOR
            </span>
          </div>
          <button
            onClick={handleDemo}
            disabled={loading}
            className="w-full py-3 px-4 mb-6 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white font-semibold text-sm flex items-center justify-center gap-2 transition disabled:opacity-50 shadow-lg shadow-blue-500/20"
          >
            <span>Quick Launch Demo Account ($100,000)</span>
            <ArrowRight className="w-4 h-4" />
          </button>

          <div className="relative flex py-2 items-center mb-5">
            <div className="flex-grow border-t border-terminal-border" />
            <span className="flex-shrink mx-3 text-[11px] uppercase tracking-wider text-terminal-muted">
              or sign in with account
            </span>
            <div className="flex-grow border-t border-terminal-border" />
          </div>

          <div className="flex gap-2 mb-4 bg-terminal-bg p-1 rounded-lg border border-terminal-border">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`flex-1 py-1.5 text-xs font-medium rounded-md transition ${
                mode === "login"
                  ? "bg-terminal-card text-white"
                  : "text-terminal-muted hover:text-white"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`flex-1 py-1.5 text-xs font-medium rounded-md transition ${
                mode === "register"
                  ? "bg-terminal-card text-white"
                  : "text-terminal-muted hover:text-white"
              }`}
            >
              Create Account
            </button>
          </div>

          {error && (
            <div className="mb-4 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-red-400 text-xs">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === "register" && (
              <>
                <div>
                  <label className="block text-xs text-terminal-muted mb-1">Email</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="trader@example.com"
                    className="w-full px-3 py-2 rounded-lg bg-terminal-bg border border-terminal-border text-sm text-white focus:outline-none focus:border-terminal-accent"
                  />
                </div>
                {betaStatus?.invite_only_enabled && (
                  <div>
                    <label className="block text-xs text-terminal-muted mb-1">
                      Beta Invite Code ({betaStatus.spots_remaining} spots left)
                    </label>
                    <input
                      type="text"
                      required
                      value={inviteCode}
                      onChange={(e) => setInviteCode(e.target.value.toUpperCase())}
                      placeholder="BETA-XXXXXX"
                      className="w-full px-3 py-2 rounded-lg bg-terminal-bg border border-terminal-accent/50 text-sm font-mono text-white focus:outline-none focus:border-terminal-accent"
                    />
                  </div>
                )}
              </>
            )}

            <div>
              <label className="block text-xs text-terminal-muted mb-1">
                {mode === "login" ? "Username or Email" : "Username"}
              </label>
              <input
                type="text"
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder={mode === "login" ? "demo_trader" : "quant_trader"}
                className="w-full px-3 py-2 rounded-lg bg-terminal-bg border border-terminal-border text-sm text-white focus:outline-none focus:border-terminal-accent"
              />
            </div>

            <div>
              <label className="block text-xs text-terminal-muted mb-1">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full px-3 py-2 rounded-lg bg-terminal-bg border border-terminal-border text-sm text-white focus:outline-none focus:border-terminal-accent"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-lg bg-terminal-card hover:bg-terminal-hover border border-terminal-border text-white text-sm font-medium transition disabled:opacity-50"
            >
              {loading ? "Authenticating..." : mode === "login" ? "Sign In" : "Create Paper Account"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
