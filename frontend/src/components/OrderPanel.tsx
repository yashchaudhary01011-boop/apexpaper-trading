"use client";

import React, { useEffect, useMemo, useState } from "react";
import { Calculator, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import { Instrument, MarketTick, SimulatorConfig, TradingAccount } from "@/types/trading";

interface Props {
  account: TradingAccount;
  instrument: Instrument;
  latestTick: MarketTick | null;
  fxToUsd?: number;
  simConfig: SimulatorConfig | null;
  onOrderPlaced: () => void;
  initialSide?: "BUY" | "SELL";
}

export default function OrderPanel({
  account,
  instrument,
  latestTick,
  fxToUsd = 1,
  simConfig,
  onOrderPlaced,
  initialSide,
}: Props) {
  const [side, setSide] = useState<"BUY" | "SELL">(initialSide || "BUY");

  useEffect(() => {
    if (initialSide) setSide(initialSide);
  }, [initialSide]);
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT" | "STOP" | "STOP_LIMIT">("MARKET");
  const [qtyMode, setQtyMode] = useState<"units" | "notional">("units");
  const [quantity, setQuantity] = useState<string>("0.1");
  const [notionalInput, setNotionalInput] = useState<string>("1000");
  const [limitPrice, setLimitPrice] = useState<string>("");
  const [stopPrice, setStopPrice] = useState<string>("");
  const [leverage, setLeverage] = useState<number>(account.default_leverage || 1);
  const [stopLoss, setStopLoss] = useState<string>("");
  const [takeProfit, setTakeProfit] = useState<string>("");
  const [trailingStopPct, setTrailingStopPct] = useState<string>("");
  const [strategyTag, setStrategyTag] = useState<string>("");
  const [notes, setNotes] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [confirmPending, setConfirmPending] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);

  const refPrice = useMemo(() => {
    if (orderType === "LIMIT" && Number(limitPrice) > 0) return Number(limitPrice);
    if ((orderType === "STOP" || orderType === "STOP_LIMIT") && Number(stopPrice) > 0)
      return Number(stopPrice);
    if (!latestTick) return 0;
    return side === "BUY" ? latestTick.ask : latestTick.bid;
  }, [orderType, limitPrice, stopPrice, latestTick, side]);

  const qtyNum = useMemo(() => {
    if (qtyMode === "units") return Number(quantity) || 0;
    if (refPrice <= 0) return 0;
    return Number(
      ((Number(notionalInput) || 0) / (refPrice * fxToUsd)).toFixed(instrument.qty_precision)
    );
  }, [qtyMode, quantity, notionalInput, refPrice, fxToUsd, instrument.qty_precision]);
  const notional = qtyNum * refPrice * fxToUsd;
  const marginReq = leverage > 0 ? notional / leverage : notional;
  const feeBps =
    orderType === "LIMIT" ? simConfig?.maker_fee_bps ?? 2 : simConfig?.taker_fee_bps ?? 5;
  const estFee = notional * (feeBps / 10000);
  const slipBps = orderType === "MARKET" || orderType === "STOP" ? simConfig?.base_slippage_bps ?? 1.5 : 0;
  const estSlippage = notional * (slipBps / 10000);

  // Position sizing & risk calculator
  const riskCalc = useMemo(() => {
    const sl = Number(stopLoss);
    const tp = Number(takeProfit);
    if (!sl || sl <= 0 || refPrice <= 0 || qtyNum <= 0) return null;
    const riskPerUnit = Math.abs(refPrice - sl);
    const riskUsd = riskPerUnit * qtyNum * fxToUsd;
    const riskPct = account.equity > 0 ? (riskUsd / account.equity) * 100 : 0;
    let rr: number | null = null;
    if (tp > 0) {
      const rewardPerUnit = Math.abs(tp - refPrice);
      rr = riskPerUnit > 0 ? rewardPerUnit / riskPerUnit : null;
    }
    return { riskUsd, riskPct, rr };
  }, [stopLoss, takeProfit, refPrice, qtyNum, account.equity]);

  const applyRiskPercentSize = (pct: number) => {
    const sl = Number(stopLoss);
    if (!sl || sl <= 0 || refPrice <= 0) {
      setFeedback({ type: "err", msg: "Enter a Stop-Loss price first to auto-size by risk %." });
      return;
    }
    const riskUsd = account.equity * (pct / 100);
    const dist = Math.abs(refPrice - sl) * fxToUsd;
    if (dist <= 0) return;
    const calcQty = riskUsd / dist;
    setQtyMode("units");
    setQuantity(calcQty.toFixed(instrument.qty_precision));
  };

  const applyBuyingPowerPct = (bpPct: number) => {
    if (refPrice <= 0) return;
    const freeMargin = Math.max(0, account.equity - account.margin_used);
    const targetNotionalUsd = freeMargin * leverage * (bpPct / 100);
    if (qtyMode === "notional") {
      setNotionalInput(targetNotionalUsd.toFixed(2));
    } else {
      setQuantity((targetNotionalUsd / (refPrice * fxToUsd)).toFixed(instrument.qty_precision));
    }
  };

  const isHighRiskOrder = leverage >= 5 || (account.equity > 0 && notional > account.equity * 0.5);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isHighRiskOrder && !confirmPending) {
      setConfirmPending(true);
      return;
    }
    setConfirmPending(false);
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await api.placeOrder({
        account_id: account.id,
        symbol: instrument.symbol,
        side,
        order_type: orderType,
        quantity: qtyNum,
        leverage,
        limit_price:
          orderType === "LIMIT" || orderType === "STOP_LIMIT" ? Number(limitPrice) : null,
        stop_price:
          orderType === "STOP" || orderType === "STOP_LIMIT" ? Number(stopPrice) : null,
        stop_loss: stopLoss ? Number(stopLoss) : null,
        take_profit: takeProfit ? Number(takeProfit) : null,
        trailing_stop_pct: trailingStopPct ? Number(trailingStopPct) : null,
        strategy_tag: strategyTag.trim() || null,
        notes: notes.trim() || null,
      });
      setFeedback({
        type: "ok",
        msg: `${res.status}: ${res.side} ${res.filled_quantity || res.quantity} ${res.symbol} ${
          res.avg_fill_price ? `@ $${res.avg_fill_price.toFixed(instrument.price_precision)}` : ""
        }`,
      });
      onOrderPlaced();
    } catch (err: any) {
      setFeedback({ type: "err", msg: err.message || "Order rejected" });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-terminal-panel border border-terminal-border rounded-lg p-3 overflow-y-auto">
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs font-semibold uppercase tracking-wider text-terminal-muted">
          Order Ticket
        </span>
        <span className="text-[10px] px-1.5 py-0.5 rounded bg-terminal-accent/15 text-terminal-accent font-mono">
          PAPER SIM
        </span>
      </div>

      {account.is_trading_halted && (
        <div className="mb-3 p-2.5 rounded-md bg-red-500/10 border border-red-500/30 text-red-400 text-xs flex items-start gap-2">
          <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{account.halt_reason || "Trading halted by risk rules."}</span>
        </div>
      )}

      {/* Buy / Sell Tabs */}
      <div className="grid grid-cols-2 gap-1.5 mb-3 bg-terminal-bg p-1 rounded-lg border border-terminal-border">
        <button
          type="button"
          onClick={() => setSide("BUY")}
          className={`py-2 rounded-md text-xs font-bold transition ${
            side === "BUY"
              ? "bg-terminal-bull text-white shadow"
              : "text-terminal-muted hover:text-white"
          }`}
        >
          BUY / LONG
        </button>
        <button
          type="button"
          onClick={() => setSide("SELL")}
          className={`py-2 rounded-md text-xs font-bold transition ${
            side === "SELL"
              ? "bg-terminal-bear text-white shadow"
              : "text-terminal-muted hover:text-white"
          }`}
        >
          SELL / SHORT
        </button>
      </div>

      {/* Order Type Selector */}
      <div className="grid grid-cols-4 gap-1 mb-3">
        {(["MARKET", "LIMIT", "STOP", "STOP_LIMIT"] as const).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setOrderType(t)}
            className={`py-1.5 text-[10px] font-semibold rounded border transition ${
              orderType === t
                ? "bg-terminal-hover border-terminal-accent text-white"
                : "bg-terminal-bg border-terminal-border text-terminal-muted hover:text-white"
            }`}
          >
            {t.replace("_", "-")}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} className="space-y-2.5 flex-1 flex flex-col">
        {/* Bid / Ask Reference */}
        <div className="flex justify-between text-[11px] font-mono bg-terminal-bg px-2.5 py-1.5 rounded border border-terminal-border/70">
          <span className="text-terminal-muted">
            Bid:{" "}
            <b className="text-terminal-bear">
              {latestTick ? latestTick.bid.toFixed(instrument.price_precision) : "—"}
            </b>
          </span>
          <span className="text-terminal-muted">
            Ask:{" "}
            <b className="text-terminal-bull">
              {latestTick ? latestTick.ask.toFixed(instrument.price_precision) : "—"}
            </b>
          </span>
        </div>

        {(orderType === "STOP" || orderType === "STOP_LIMIT") && (
          <div>
            <label className="block text-[11px] text-terminal-muted mb-1">Stop Trigger Price</label>
            <input
              type="number"
              step="any"
              required
              value={stopPrice}
              onChange={(e) => setStopPrice(e.target.value)}
              placeholder={latestTick ? latestTick.price.toFixed(instrument.price_precision) : "0.00"}
              className="w-full px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
            />
          </div>
        )}

        {(orderType === "LIMIT" || orderType === "STOP_LIMIT") && (
          <div>
            <label className="block text-[11px] text-terminal-muted mb-1">Limit Price</label>
            <input
              type="number"
              step="any"
              required
              value={limitPrice}
              onChange={(e) => setLimitPrice(e.target.value)}
              placeholder={latestTick ? latestTick.price.toFixed(instrument.price_precision) : "0.00"}
              className="w-full px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
            />
          </div>
        )}

        <div>
          <div className="flex items-center justify-between mb-1">
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setQtyMode("units")}
                className={`px-1.5 py-0.5 text-[10px] rounded ${
                  qtyMode === "units"
                    ? "bg-terminal-hover text-white font-semibold"
                    : "text-terminal-muted hover:text-white"
                }`}
              >
                {instrument.base_asset}
              </button>
              <button
                type="button"
                onClick={() => setQtyMode("notional")}
                className={`px-1.5 py-0.5 text-[10px] rounded ${
                  qtyMode === "notional"
                    ? "bg-terminal-hover text-white font-semibold"
                    : "text-terminal-muted hover:text-white"
                }`}
              >
                USD
              </button>
            </div>
            <span className="text-[11px] font-mono text-terminal-muted">
              {qtyMode === "units"
                ? `≈ $${notional.toLocaleString(undefined, { maximumFractionDigits: 2 })}`
                : `≈ ${qtyNum} ${instrument.base_asset}`}
            </span>
          </div>
          <input
            type="number"
            step="any"
            min="0.00001"
            required
            value={qtyMode === "units" ? quantity : notionalInput}
            onChange={(e) =>
              qtyMode === "units" ? setQuantity(e.target.value) : setNotionalInput(e.target.value)
            }
            className="w-full px-2.5 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
          />
          <div className="flex gap-1 mt-1.5">
            {[25, 50, 75, 100].map((bp) => (
              <button
                key={bp}
                type="button"
                onClick={() => applyBuyingPowerPct(bp)}
                className="flex-1 py-1 text-[10px] rounded bg-terminal-bg hover:bg-terminal-hover border border-terminal-border text-terminal-muted hover:text-white transition"
                title={`Use ${bp}% of available buying power`}
              >
                {bp}%
              </button>
            ))}
          </div>
          <div className="flex gap-1 mt-1">
            {[0.5, 1, 2].map((rPct) => (
              <button
                key={rPct}
                type="button"
                onClick={() => applyRiskPercentSize(rPct)}
                className="flex-1 py-1 text-[10px] rounded bg-terminal-bg hover:bg-terminal-hover border border-terminal-border text-terminal-muted hover:text-white transition"
                title={`Auto-size for ${rPct}% account risk using Stop-Loss`}
              >
                {rPct}% Risk
              </button>
            ))}
          </div>
        </div>

        {/* Leverage */}
        <div>
          <div className="flex justify-between text-[11px] mb-1">
            <span className="text-terminal-muted">Leverage</span>
            <span className="font-mono text-white font-semibold">{leverage}x</span>
          </div>
          <input
            type="range"
            min={1}
            max={account.max_leverage}
            step={1}
            value={leverage}
            onChange={(e) => setLeverage(Number(e.target.value))}
            className="w-full accent-terminal-accent"
          />
        </div>

        {/* SL / TP / Trailing Stop */}
        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-[11px] text-terminal-muted mb-1">Stop Loss</label>
            <input
              type="number"
              step="any"
              value={stopLoss}
              onChange={(e) => setStopLoss(e.target.value)}
              placeholder="Optional"
              className="w-full px-2 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-bear"
            />
          </div>
          <div>
            <label className="block text-[11px] text-terminal-muted mb-1">Take Profit</label>
            <input
              type="number"
              step="any"
              value={takeProfit}
              onChange={(e) => setTakeProfit(e.target.value)}
              placeholder="Optional"
              className="w-full px-2 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-bull"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label className="block text-[11px] text-terminal-muted mb-1">Trailing Stop %</label>
            <input
              type="number"
              step="0.1"
              min="0.1"
              max="50"
              value={trailingStopPct}
              onChange={(e) => setTrailingStopPct(e.target.value)}
              placeholder="e.g. 1.5"
              className="w-full px-2 py-1.5 text-xs font-mono rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
            />
          </div>
          <div>
            <label className="block text-[11px] text-terminal-muted mb-1">Strategy Tag</label>
            <input
              type="text"
              value={strategyTag}
              onChange={(e) => setStrategyTag(e.target.value)}
              placeholder="Breakout"
              className="w-full px-2 py-1.5 text-xs rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
            />
          </div>
        </div>

        <div>
          <label className="block text-[11px] text-terminal-muted mb-1">Order Notes (Optional)</label>
          <input
            type="text"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Setup rationale..."
            className="w-full px-2 py-1.5 text-xs rounded bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
          />
        </div>

        {/* Cost & Risk Breakdown */}
        <div className="bg-terminal-bg rounded-md p-2.5 border border-terminal-border/80 space-y-1 text-[11px]">
          <div className="flex items-center gap-1.5 text-terminal-muted font-medium mb-1">
            <Calculator className="w-3.5 h-3.5 text-terminal-accent" />
            <span>Execution &amp; Risk Estimate</span>
          </div>
          <div className="flex justify-between">
            <span className="text-terminal-muted">Margin Required</span>
            <span className="font-mono text-white">${marginReq.toFixed(2)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-terminal-muted">Est. Fee ({feeBps} bps)</span>
            <span className="font-mono text-terminal-text">${estFee.toFixed(2)}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-terminal-muted">Est. Slippage ({slipBps} bps)</span>
            <span className="font-mono text-terminal-text">${estSlippage.toFixed(2)}</span>
          </div>
          {riskCalc && (
            <>
              <div className="flex justify-between pt-1 border-t border-terminal-border/60">
                <span className="text-terminal-muted">Position Risk</span>
                <span className="font-mono text-terminal-warn">
                  ${riskCalc.riskUsd.toFixed(2)} ({riskCalc.riskPct.toFixed(2)}%)
                </span>
              </div>
              {riskCalc.rr !== null && (
                <div className="flex justify-between">
                  <span className="text-terminal-muted">Reward : Risk</span>
                  <span className="font-mono text-terminal-bull">{riskCalc.rr.toFixed(2)}R</span>
                </div>
              )}
            </>
          )}
        </div>

        {feedback && (
          <div
            className={`p-2 rounded text-[11px] border ${
              feedback.type === "ok"
                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-400"
                : "bg-red-500/10 border-red-500/30 text-red-400"
            }`}
          >
            {feedback.msg}
          </div>
        )}

        <div className="sticky bottom-0 pt-2 pb-1 bg-terminal-panel space-y-1.5">
          {confirmPending && (
            <div className="p-2 rounded-lg bg-amber-500/10 border border-amber-500/40 text-amber-300 text-[11px] flex items-center justify-between gap-2">
              <span>
                High-risk order ({leverage}x · ${notional.toFixed(0)} notional). Tap again to confirm.
              </span>
              <button
                type="button"
                onClick={() => setConfirmPending(false)}
                className="underline text-white shrink-0"
              >
                Cancel
              </button>
            </div>
          )}
          <button
            type="submit"
            disabled={submitting || !latestTick || account.is_trading_halted}
            className={`w-full py-3 rounded-xl font-bold text-xs text-white shadow-lg transition disabled:opacity-50 ${
              confirmPending
                ? "bg-amber-600 hover:bg-amber-500 shadow-amber-950/50"
                : side === "BUY"
                ? "bg-terminal-bull hover:bg-emerald-600 shadow-emerald-950/50"
                : "bg-terminal-bear hover:bg-red-600 shadow-red-950/50"
            }`}
          >
            {submitting
              ? "Simulating Execution..."
              : confirmPending
              ? `Confirm ${side === "BUY" ? "Buy / Long" : "Sell / Short"} ${instrument.base_asset}`
              : `${side === "BUY" ? "Buy / Long" : "Sell / Short"} ${instrument.base_asset}`}
          </button>
        </div>
      </form>
    </div>
  );
}
