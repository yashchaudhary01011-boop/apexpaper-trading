"use client";

import React, { useState } from "react";
import { PlusCircle, RotateCcw, ShieldCheck, Trash2 } from "lucide-react";
import { api, setToken } from "@/lib/api";
import { TradingAccount } from "@/types/trading";

interface Props {
  accounts: TradingAccount[];
  activeAccount: TradingAccount;
  onSelectAccount: (acc: TradingAccount) => void;
  onRefreshAccounts: () => void;
}

export default function PortfolioView({
  accounts,
  activeAccount,
  onSelectAccount,
  onRefreshAccounts,
}: Props) {
  const [newName, setNewName] = useState("");
  const [newBalance, setNewBalance] = useState("50000");
  const [resetBal, setResetBal] = useState(String(activeAccount.initial_balance));
  const [busy, setBusy] = useState(false);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setBusy(true);
    try {
      await api.createAccount({
        name: newName.trim(),
        initial_balance: Number(newBalance) || 100000,
      });
      setNewName("");
      onRefreshAccounts();
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setBusy(true);
    try {
      await api.resetAccount(activeAccount.id, Number(resetBal) || activeAccount.initial_balance);
      onRefreshAccounts();
    } finally {
      setBusy(false);
    }
  };

  const handleUnhalt = async () => {
    setBusy(true);
    try {
      await api.updateAccount(activeAccount.id, { is_trading_halted: false });
      onRefreshAccounts();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <div className="grid md:grid-cols-2 gap-4">
        {/* Virtual Accounts List */}
        <div className="bg-terminal-panel border border-terminal-border rounded-lg p-4 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
            Virtual Trading Accounts
          </h3>
          <div className="space-y-2">
            {accounts.map((rawAcc) => {
              const acc = rawAcc.id === activeAccount.id ? activeAccount : rawAcc;
              return (
              <button
                key={acc.id}
                onClick={() => onSelectAccount(acc)}
                className={`w-full text-left p-3 rounded-lg border transition flex items-center justify-between ${
                  acc.id === activeAccount.id
                    ? "bg-terminal-hover border-terminal-accent"
                    : "bg-terminal-bg border-terminal-border hover:border-terminal-muted"
                }`}
              >
                <div>
                  <div className="text-xs font-bold text-white">{acc.name}</div>
                  <div className="text-[11px] text-terminal-muted">
                    Initial: ${acc.initial_balance.toLocaleString()} · Max DD: {acc.max_drawdown_pct}%
                  </div>
                </div>
                <div className="text-right font-mono">
                  <div className="text-xs font-bold text-white">${acc.equity.toLocaleString()}</div>
                  <div
                    className={`text-[11px] ${
                      acc.realized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                    }`}
                  >
                    {acc.realized_pnl >= 0 ? "+" : ""}${acc.realized_pnl.toFixed(2)}
                  </div>
                </div>
              </button>
              );
            })}
          </div>

          <form onSubmit={handleCreate} className="pt-3 border-t border-terminal-border space-y-2">
            <div className="text-[11px] font-semibold text-terminal-muted">
              Create New Virtual Account
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Account Name (e.g. Swing Test)"
                className="flex-1 px-2.5 py-1.5 text-xs rounded bg-terminal-bg border border-terminal-border text-white"
              />
              <input
                type="number"
                required
                min={100}
                value={newBalance}
                onChange={(e) => setNewBalance(e.target.value)}
                className="w-28 px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white"
              />
              <button
                type="submit"
                disabled={busy}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded bg-terminal-accent text-white text-xs font-semibold"
              >
                <PlusCircle className="w-3.5 h-3.5" /> Add
              </button>
            </div>
          </form>
        </div>

        {/* Account Risk & Reset */}
        <div className="bg-terminal-panel border border-terminal-border rounded-lg p-4 space-y-4">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
            Risk Rules &amp; Account Reset ({activeAccount.name})
          </h3>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="bg-terminal-bg p-3 rounded border border-terminal-border/70">
              <div className="text-terminal-muted mb-1">Daily Loss Limit</div>
              <div className="font-mono font-bold text-white">
                {activeAccount.daily_loss_limit_pct}% (Current: {activeAccount.daily_pnl_pct.toFixed(2)}%)
              </div>
            </div>
            <div className="bg-terminal-bg p-3 rounded border border-terminal-border/70">
              <div className="text-terminal-muted mb-1">Max Drawdown</div>
              <div className="font-mono font-bold text-white">
                {activeAccount.max_drawdown_pct}% (Current: {activeAccount.drawdown_pct.toFixed(2)}%)
              </div>
            </div>
          </div>

          {activeAccount.is_trading_halted && (
            <div className="p-3 rounded bg-red-500/10 border border-red-500/30 flex items-center justify-between text-xs">
              <span className="text-red-400">{activeAccount.halt_reason}</span>
              <button
                onClick={handleUnhalt}
                disabled={busy}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-terminal-accent text-white font-semibold"
              >
                <ShieldCheck className="w-3.5 h-3.5" /> Resume Trading
              </button>
            </div>
          )}

          <div className="pt-3 border-t border-terminal-border space-y-2">
            <div className="text-xs font-semibold text-white">Reset Paper Account</div>
            <p className="text-[11px] text-terminal-muted">
              Clears all open positions, pending orders, and trade history for this virtual account.
            </p>
            <div className="flex gap-2">
              <input
                type="number"
                min={100}
                value={resetBal}
                onChange={(e) => setResetBal(e.target.value)}
                className="w-36 px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white"
              />
              <button
                onClick={handleReset}
                disabled={busy}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-400 text-xs font-semibold transition"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Reset Account
              </button>
            </div>
          </div>

          <div className="pt-3 border-t border-terminal-border flex items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold text-white">Delete User Account</div>
              <div className="text-[11px] text-terminal-muted">
                Permanently deletes your profile and all paper trading data.
              </div>
            </div>
            <button
              onClick={async () => {
                if (!window.confirm("Permanently delete your user account and all data?")) return;
                setBusy(true);
                try {
                  await api.deleteUser();
                  setToken(null);
                  window.location.reload();
                } finally {
                  setBusy(false);
                }
              }}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded bg-red-600/20 hover:bg-red-600/40 border border-red-500/50 text-red-300 text-xs font-semibold transition shrink-0"
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete Account
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
