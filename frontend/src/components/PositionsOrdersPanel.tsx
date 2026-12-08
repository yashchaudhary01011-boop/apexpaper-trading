"use client";

import React, { useState } from "react";
import { X, Edit3, Check, AlertCircle } from "lucide-react";
import { api } from "@/lib/api";
import { Instrument, Order, Position, Trade } from "@/types/trading";
import { currencySymbol } from "@/components/Watchlist";

interface Props {
  positions: Position[];
  orders: Order[];
  trades: Trade[];
  instruments?: Instrument[];
  onRefresh: () => void;
  onSelectSymbol: (symbol: string) => void;
}

export default function PositionsOrdersPanel({
  positions,
  orders,
  trades,
  instruments = [],
  onRefresh,
  onSelectSymbol,
}: Props) {
  const quoteSym = (symbol: string) => {
    const inst = instruments.find((i) => i.symbol === symbol);
    return currencySymbol(inst?.quote_asset || "USD");
  };
  const fmtSignedUsd = (n: number) =>
    `${n >= 0 ? "+" : "-"}$${Math.abs(n).toFixed(2)}`;
  const fmtPrice = (n: number) =>
    n.toLocaleString(undefined, { maximumFractionDigits: 4 });
  const [tab, setTab] = useState<"positions" | "orders" | "order_history" | "history">("positions");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editSl, setEditSl] = useState("");
  const [editTp, setEditTp] = useState("");
  const [editTrail, setEditTrail] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const pendingOrders = orders.filter(
    (o) => o.status === "PENDING" || o.status === "PARTIALLY_FILLED"
  );

  const handleClose = async (pos: Position, pct: number) => {
    setBusyId(pos.id);
    setErrorMsg(null);
    try {
      const qty = pct < 100 ? Number((pos.quantity * (pct / 100)).toFixed(6)) : undefined;
      await api.closePosition(pos.id, qty);
      onRefresh();
    } catch (e: any) {
      setErrorMsg(e.message || "Failed to close position");
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveRisk = async (posId: string) => {
    setBusyId(posId);
    setErrorMsg(null);
    try {
      await api.updatePositionRisk(posId, {
        stop_loss: editSl ? Number(editSl) : null,
        take_profit: editTp ? Number(editTp) : null,
        trailing_stop_pct: editTrail ? Number(editTrail) : null,
      });
      setEditingId(null);
      onRefresh();
    } catch (e: any) {
      setErrorMsg(e.message || "Failed to update SL/TP/Trailing Stop");
    } finally {
      setBusyId(null);
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    setBusyId(orderId);
    setErrorMsg(null);
    try {
      await api.cancelOrder(orderId);
      onRefresh();
    } catch (e: any) {
      setErrorMsg(e.message || "Failed to cancel order");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="flex flex-col h-full bg-terminal-panel border border-terminal-border rounded-lg overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-2.5 py-2 border-b border-terminal-border bg-terminal-card/40">
        <div className="flex items-center gap-1 overflow-x-auto no-scrollbar w-full md:w-auto">
          <button
            onClick={() => setTab("positions")}
            className={`px-2 py-1 text-[11px] sm:text-xs font-medium rounded-md whitespace-nowrap transition ${
              tab === "positions"
                ? "bg-terminal-hover text-white"
                : "text-terminal-muted hover:text-white"
            }`}
          >
            Positions ({positions.length})
          </button>
          <button
            onClick={() => setTab("orders")}
            className={`px-2 py-1 text-[11px] sm:text-xs font-medium rounded-md whitespace-nowrap transition ${
              tab === "orders"
                ? "bg-terminal-hover text-white"
                : "text-terminal-muted hover:text-white"
            }`}
          >
            Pending ({pendingOrders.length})
          </button>
          <button
            onClick={() => setTab("order_history")}
            className={`px-2 py-1 text-[11px] sm:text-xs font-medium rounded-md whitespace-nowrap transition ${
              tab === "order_history"
                ? "bg-terminal-hover text-white"
                : "text-terminal-muted hover:text-white"
            }`}
          >
            Orders ({orders.length})
          </button>
          <button
            onClick={() => setTab("history")}
            className={`px-2 py-1 text-[11px] sm:text-xs font-medium rounded-md whitespace-nowrap transition ${
              tab === "history"
                ? "bg-terminal-hover text-white"
                : "text-terminal-muted hover:text-white"
            }`}
          >
            Closed ({trades.length})
          </button>
        </div>

        {errorMsg && (
          <div className="flex items-center gap-1.5 text-[11px] text-terminal-bear bg-red-500/10 border border-red-500/30 px-2 py-0.5 rounded">
            <AlertCircle className="w-3.5 h-3.5 shrink-0" />
            <span>{errorMsg}</span>
            <button onClick={() => setErrorMsg(null)} className="ml-1 hover:text-white">
              <X className="w-3 h-3" />
            </button>
          </div>
        )}
      </div>

      <div className="flex-1 overflow-auto">
        {tab === "positions" && (
          <>
          {/* Mobile Native Position Cards */}
          <div className="md:hidden p-2 space-y-2">
            {positions.length === 0 ? (
              <div className="text-center py-8 text-xs text-terminal-muted">
                No open positions yet. Tap BUY or SELL on Trade to begin.
              </div>
            ) : (
              positions.map((pos) => (
                <div
                  key={pos.id}
                  className="bg-terminal-bg border border-terminal-border rounded-xl p-3 space-y-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <button
                        type="button"
                        onClick={() => onSelectSymbol(pos.symbol)}
                        className="font-bold text-sm text-white hover:text-terminal-accent truncate"
                      >
                        {pos.symbol}
                      </button>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          pos.side === "LONG"
                            ? "bg-emerald-500/15 text-terminal-bull"
                            : "bg-red-500/15 text-terminal-bear"
                        }`}
                      >
                        {pos.side}
                      </span>
                      <span className="text-[10px] text-terminal-muted font-mono">
                        {pos.leverage}x
                      </span>
                    </div>
                    <div
                      className={`text-right font-mono text-xs font-bold ${
                        pos.unrealized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {fmtSignedUsd(pos.unrealized_pnl)} ({pos.unrealized_pnl_pct.toFixed(2)}%)
                    </div>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-[11px] font-mono bg-terminal-panel/60 rounded-lg p-2">
                    <div>
                      <div className="text-[9px] text-terminal-muted uppercase">Qty</div>
                      <div className="text-white">{pos.quantity}</div>
                    </div>
                    <div>
                      <div className="text-[9px] text-terminal-muted uppercase">Entry</div>
                      <div className="text-white">
                        {quoteSym(pos.symbol)}{fmtPrice(pos.avg_entry_price)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[9px] text-terminal-muted uppercase">Mark</div>
                      <div className="text-white">
                        {quoteSym(pos.symbol)}{fmtPrice(pos.mark_price)}
                      </div>
                    </div>
                  </div>

                  {editingId === pos.id ? (
                    <div className="flex items-center gap-1.5">
                      <input
                        type="number"
                        step="any"
                        value={editSl}
                        onChange={(e) => setEditSl(e.target.value)}
                        placeholder="SL"
                        className="flex-1 min-w-0 px-2 py-1 bg-terminal-panel border border-terminal-border rounded text-xs font-mono"
                      />
                      <input
                        type="number"
                        step="any"
                        value={editTp}
                        onChange={(e) => setEditTp(e.target.value)}
                        placeholder="TP"
                        className="flex-1 min-w-0 px-2 py-1 bg-terminal-panel border border-terminal-border rounded text-xs font-mono"
                      />
                      <button
                        type="button"
                        onClick={() => handleSaveRisk(pos.id)}
                        className="px-2.5 py-1 rounded bg-terminal-bull/20 text-terminal-bull text-xs font-semibold"
                      >
                        Save
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="px-2 py-1 rounded bg-terminal-panel text-terminal-muted text-xs"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <div className="flex items-center justify-between gap-2">
                      <button
                        type="button"
                        onClick={() => {
                          setEditingId(pos.id);
                          setEditSl(pos.stop_loss ? String(pos.stop_loss) : "");
                          setEditTp(pos.take_profit ? String(pos.take_profit) : "");
                          setEditTrail(pos.trailing_stop_pct ? String(pos.trailing_stop_pct) : "");
                        }}
                        className="px-2.5 py-1.5 rounded-lg bg-terminal-panel border border-terminal-border text-[11px] text-terminal-muted hover:text-white flex items-center gap-1"
                      >
                        <Edit3 className="w-3 h-3" /> SL/TP
                      </button>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => handleClose(pos, 50)}
                          disabled={busyId === pos.id}
                          className="px-2.5 py-1.5 rounded-lg bg-terminal-panel border border-terminal-border text-[11px] text-white font-medium disabled:opacity-50"
                        >
                          Close 50%
                        </button>
                        <button
                          type="button"
                          onClick={() => handleClose(pos, 100)}
                          disabled={busyId === pos.id}
                          className="px-3 py-1.5 rounded-lg bg-red-500/15 border border-red-500/30 text-terminal-bear text-[11px] font-bold disabled:opacity-50"
                        >
                          Close
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <table className="hidden md:table w-full text-xs">
            <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60 sticky top-0">
              <tr>
                <th className="text-left px-2 py-2">Symbol</th>
                <th className="text-left px-1.5 py-2">Side</th>
                <th className="text-right px-1.5 py-2">Qty</th>
                <th className="text-right px-1.5 py-2">Entry</th>
                <th className="text-right px-1.5 py-2">Mark</th>
                <th className="text-right px-1.5 py-2 hidden xl:table-cell">Liq.</th>
                <th className="text-right px-1.5 py-2">SL / TP</th>
                <th className="text-right px-1.5 py-2">Unrealized P&amp;L</th>
                <th className="text-right px-2 py-2">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/40">
              {positions.length === 0 ? (
                <tr>
                  <td colSpan={9} className="text-center py-8 text-terminal-muted">
                    No open positions yet.
                  </td>
                </tr>
              ) : (
                positions.map((pos) => (
                  <tr key={pos.id} className="hover:bg-terminal-card/50">
                    <td className="px-3 py-2 font-semibold">
                      <button
                        onClick={() => onSelectSymbol(pos.symbol)}
                        className="text-white hover:text-terminal-accent"
                      >
                        {pos.symbol}
                      </button>
                      <span className="ml-1.5 text-[10px] text-terminal-muted">
                        {pos.leverage}x
                      </span>
                    </td>
                    <td className="px-2 py-2">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                          pos.side === "LONG"
                            ? "bg-emerald-500/15 text-terminal-bull"
                            : "bg-red-500/15 text-terminal-bear"
                        }`}
                      >
                        {pos.side}
                      </span>
                    </td>
                    <td className="px-2 py-2 text-right font-mono">{pos.quantity}</td>
                    <td className="px-2 py-2 text-right font-mono">
                      {quoteSym(pos.symbol)}{pos.avg_entry_price.toLocaleString()}
                    </td>
                    <td className="px-2 py-2 text-right font-mono">
                      {quoteSym(pos.symbol)}{pos.mark_price.toLocaleString()}
                    </td>
                    <td className="px-1.5 py-2 text-right font-mono text-terminal-warn hidden xl:table-cell">
                      {pos.liquidation_price ? `${quoteSym(pos.symbol)}${pos.liquidation_price.toLocaleString()}` : "—"}
                    </td>
                    <td className="px-2 py-2 text-right font-mono">
                      {editingId === pos.id ? (
                        <div className="flex items-center justify-end gap-1">
                          <input
                            type="number"
                            step="any"
                            value={editSl}
                            onChange={(e) => setEditSl(e.target.value)}
                            placeholder="SL"
                            className="w-16 px-1 py-0.5 bg-terminal-bg border border-terminal-border rounded text-[11px]"
                          />
                          <input
                            type="number"
                            step="any"
                            value={editTp}
                            onChange={(e) => setEditTp(e.target.value)}
                            placeholder="TP"
                            className="w-16 px-1 py-0.5 bg-terminal-bg border border-terminal-border rounded text-[11px]"
                          />
                          <input
                            type="number"
                            step="0.1"
                            value={editTrail}
                            onChange={(e) => setEditTrail(e.target.value)}
                            placeholder="Tr%"
                            className="w-12 px-1 py-0.5 bg-terminal-bg border border-terminal-border rounded text-[11px]"
                          />
                          <button
                            onClick={() => handleSaveRisk(pos.id)}
                            className="p-1 text-terminal-bull hover:bg-terminal-hover rounded"
                            title="Save"
                          >
                            <Check className="w-3.5 h-3.5" />
                          </button>
                          <button
                            onClick={() => setEditingId(null)}
                            className="p-1 text-terminal-muted hover:text-white rounded"
                            title="Cancel"
                          >
                            <X className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      ) : (
                        <span className="text-[11px] text-terminal-muted">
                          {pos.stop_loss ? `${quoteSym(pos.symbol)}${pos.stop_loss}` : "—"} /{" "}
                          {pos.take_profit ? `${quoteSym(pos.symbol)}${pos.take_profit}` : "—"}
                          {pos.trailing_stop_pct
                            ? ` / ${pos.trailing_stop_pct}% (${quoteSym(pos.symbol)}${pos.trailing_stop_price ?? "—"})`
                            : ""}
                        </span>
                      )}
                    </td>
                    <td
                      className={`px-2 py-2 text-right font-mono font-semibold ${
                        pos.unrealized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {pos.unrealized_pnl >= 0 ? "+" : ""}${pos.unrealized_pnl.toFixed(2)} (
                      {pos.unrealized_pnl_pct.toFixed(2)}%)
                    </td>
                    <td className="px-3 py-2 text-right">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          onClick={() => {
                            setEditingId(pos.id);
                            setEditSl(pos.stop_loss ? String(pos.stop_loss) : "");
                            setEditTp(pos.take_profit ? String(pos.take_profit) : "");
                            setEditTrail(pos.trailing_stop_pct ? String(pos.trailing_stop_pct) : "");
                          }}
                          className="p-1 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
                          title="Edit SL/TP/Trailing Stop"
                        >
                          <Edit3 className="w-3 h-3" />
                        </button>
                        {[25, 50].map((pct) => (
                          <button
                            key={pct}
                            onClick={() => handleClose(pos, pct)}
                            disabled={busyId === pos.id}
                            className="px-1.5 py-1 rounded bg-terminal-bg hover:bg-terminal-hover border border-terminal-border text-terminal-muted hover:text-white text-[10px] font-mono transition"
                            title={`Close ${pct}% of position`}
                          >
                            {pct}%
                          </button>
                        ))}
                        <button
                          onClick={() => handleClose(pos, 100)}
                          disabled={busyId === pos.id}
                          className="px-2 py-1 rounded bg-red-500/15 hover:bg-red-500/30 text-terminal-bear text-[11px] font-semibold transition"
                        >
                          Close
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          </>
        )}

        {tab === "orders" && (
          <>
          <div className="md:hidden p-2 space-y-2">
            {pendingOrders.length === 0 ? (
              <div className="text-center py-8 text-xs text-terminal-muted">
                No pending limit or stop orders.
              </div>
            ) : (
              pendingOrders.map((ord) => (
                <div key={ord.id} className="bg-terminal-bg border border-terminal-border rounded-xl p-3 flex items-center justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-white">{ord.symbol}</span>
                      <span className={`text-[10px] font-bold ${ord.side === "BUY" ? "text-terminal-bull" : "text-terminal-bear"}`}>{ord.side}</span>
                      <span className="text-[10px] font-mono text-terminal-muted">{ord.order_type}</span>
                    </div>
                    <div className="text-[11px] font-mono text-terminal-muted mt-0.5">
                      Qty {ord.quantity} · {ord.limit_price ? `Lim $${fmtPrice(ord.limit_price)}` : ord.stop_price ? `Stop $${fmtPrice(ord.stop_price)}` : "—"}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleCancelOrder(ord.id)}
                    disabled={busyId === ord.id}
                    className="px-2.5 py-1.5 rounded-lg bg-terminal-panel border border-terminal-border text-terminal-bear text-[11px] font-semibold"
                  >
                    Cancel
                  </button>
                </div>
              ))
            )}
          </div>
          <table className="hidden md:table w-full text-xs">
            <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60 sticky top-0">
              <tr>
                <th className="text-left px-3 py-2">Symbol</th>
                <th className="text-left px-2 py-2">Type</th>
                <th className="text-left px-2 py-2">Side</th>
                <th className="text-right px-2 py-2">Qty (Rem)</th>
                <th className="text-right px-2 py-2">Trigger / Limit</th>
                <th className="text-left px-2 py-2">Status</th>
                <th className="text-right px-3 py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/40">
              {pendingOrders.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-8 text-terminal-muted">
                    No pending limit or stop orders.
                  </td>
                </tr>
              ) : (
                pendingOrders.map((ord) => (
                  <tr key={ord.id} className="hover:bg-terminal-card/50">
                    <td className="px-3 py-2 font-semibold text-white">{ord.symbol}</td>
                    <td className="px-2 py-2 font-mono">{ord.order_type}</td>
                    <td
                      className={`px-2 py-2 font-bold ${
                        ord.side === "BUY" ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {ord.side}
                    </td>
                    <td className="px-2 py-2 text-right font-mono">
                      {ord.quantity} ({ord.remaining_quantity})
                    </td>
                    <td className="px-2 py-2 text-right font-mono">
                      {ord.stop_price ? `Stop $${ord.stop_price} ` : ""}
                      {ord.limit_price ? `Lim $${ord.limit_price}` : ""}
                    </td>
                    <td className="px-2 py-2 text-terminal-warn">{ord.status}</td>
                    <td className="px-3 py-2 text-right">
                      <button
                        onClick={() => handleCancelOrder(ord.id)}
                        disabled={busyId === ord.id}
                        className="inline-flex items-center gap-1 px-2 py-1 rounded bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-terminal-bear text-[11px]"
                      >
                        <X className="w-3 h-3" /> Cancel
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          </>
        )}

        {tab === "order_history" && (
          <>
          <div className="md:hidden p-2 space-y-2">
            {orders.length === 0 ? (
              <div className="text-center py-8 text-xs text-terminal-muted">
                No order history yet.
              </div>
            ) : (
              orders.slice(0, 30).map((ord) => (
                <div key={ord.id} className="bg-terminal-bg border border-terminal-border rounded-xl p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-white">{ord.symbol}</span>
                      <span className={`text-[10px] font-bold ${ord.side === "BUY" ? "text-terminal-bull" : "text-terminal-bear"}`}>{ord.side}</span>
                      <span className="text-[10px] font-mono text-terminal-muted">{ord.order_type}</span>
                    </div>
                    <span className="text-[10px] font-mono text-terminal-muted">{ord.status}</span>
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-mono text-terminal-muted">
                    <span>Qty {ord.filled_quantity}/{ord.quantity}</span>
                    <span className="text-white">{ord.avg_fill_price ? `$${fmtPrice(ord.avg_fill_price)}` : "—"}</span>
                  </div>
                </div>
              ))
            )}
          </div>
          <table className="hidden md:table w-full text-xs">
            <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60 sticky top-0">
              <tr>
                <th className="text-left px-3 py-2">Symbol</th>
                <th className="text-left px-2 py-2">Type</th>
                <th className="text-left px-2 py-2">Side</th>
                <th className="text-right px-2 py-2">Filled / Qty</th>
                <th className="text-right px-2 py-2">Avg Fill</th>
                <th className="text-right px-2 py-2">Fee / Slip</th>
                <th className="text-right px-2 py-2">Latency</th>
                <th className="text-right px-3 py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/40">
              {orders.length === 0 ? (
                <tr>
                  <td colSpan={8} className="text-center py-8 text-terminal-muted">
                    No order history yet.
                  </td>
                </tr>
              ) : (
                orders.slice(0, 50).map((ord) => (
                  <tr key={ord.id} className="hover:bg-terminal-card/50">
                    <td className="px-3 py-2 font-semibold text-white">{ord.symbol}</td>
                    <td className="px-2 py-2 font-mono">{ord.order_type}</td>
                    <td
                      className={`px-2 py-2 font-bold ${
                        ord.side === "BUY" ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {ord.side}
                    </td>
                    <td className="px-2 py-2 text-right font-mono">
                      {ord.filled_quantity} / {ord.quantity}
                    </td>
                    <td className="px-2 py-2 text-right font-mono">
                      {ord.avg_fill_price ? `$${ord.avg_fill_price.toLocaleString()}` : "—"}
                    </td>
                    <td className="px-2 py-2 text-right font-mono text-terminal-muted">
                      ${ord.fee_paid.toFixed(2)} / ${ord.slippage_cost.toFixed(2)}
                    </td>
                    <td className="px-2 py-2 text-right font-mono text-terminal-muted">
                      {ord.simulated_latency_ms}ms
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-[11px]">{ord.status}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          </>
        )}

        {tab === "history" && (
          <>
          <div className="md:hidden p-2 space-y-2">
            {trades.length === 0 ? (
              <div className="text-center py-8 text-xs text-terminal-muted">
                No closed trades yet.
              </div>
            ) : (
              trades.slice(0, 25).map((t) => (
                <div key={t.id} className="bg-terminal-bg border border-terminal-border rounded-xl p-3 space-y-1">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-xs text-white">{t.symbol}</span>
                      <span className={`text-[10px] font-bold ${t.side === "LONG" ? "text-terminal-bull" : "text-terminal-bear"}`}>{t.side}</span>
                      <span className="text-[10px] text-terminal-muted">{t.close_reason}</span>
                    </div>
                    <span className={`font-mono text-xs font-bold ${t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}`}>
                      {fmtSignedUsd(t.net_pnl)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-mono text-terminal-muted">
                    <span>Qty {t.quantity}</span>
                    <span>{quoteSym(t.symbol)}{fmtPrice(t.entry_price)} → {quoteSym(t.symbol)}{fmtPrice(t.exit_price)}</span>
                  </div>
                </div>
              ))
            )}
          </div>
          <table className="hidden md:table w-full text-xs">
            <thead className="text-[10px] uppercase text-terminal-muted border-b border-terminal-border bg-terminal-bg/60 sticky top-0">
              <tr>
                <th className="text-left px-3 py-2">Symbol</th>
                <th className="text-left px-2 py-2">Side</th>
                <th className="text-right px-2 py-2">Qty</th>
                <th className="text-right px-2 py-2">Entry</th>
                <th className="text-right px-2 py-2">Exit</th>
                <th className="text-right px-2 py-2">Reason</th>
                <th className="text-right px-3 py-2">Net P&amp;L</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-terminal-border/40">
              {trades.length === 0 ? (
                <tr>
                  <td colSpan={7} className="text-center py-8 text-terminal-muted">
                    No closed trades yet.
                  </td>
                </tr>
              ) : (
                trades.slice(0, 25).map((t) => (
                  <tr key={t.id} className="hover:bg-terminal-card/50">
                    <td className="px-3 py-2 font-semibold text-white">{t.symbol}</td>
                    <td
                      className={`px-2 py-2 font-bold ${
                        t.side === "LONG" ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {t.side}
                    </td>
                    <td className="px-2 py-2 text-right font-mono">{t.quantity}</td>
                    <td className="px-2 py-2 text-right font-mono">${fmtPrice(t.entry_price)}</td>
                    <td className="px-2 py-2 text-right font-mono">${fmtPrice(t.exit_price)}</td>
                    <td className="px-2 py-2 text-right text-[10px] text-terminal-muted">
                      {t.close_reason}
                    </td>
                    <td
                      className={`px-3 py-2 text-right font-mono font-semibold ${
                        t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                      }`}
                    >
                      {fmtSignedUsd(t.net_pnl)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
          </>
        )}
      </div>
    </div>
  );
}
