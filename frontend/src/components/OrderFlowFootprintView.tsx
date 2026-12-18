"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, AlertTriangle, Layers, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { MarketTick } from "@/types/trading";

interface Props {
  symbol: string;
  timeframe: string;
  latestTick?: MarketTick | null;
}

export default function OrderFlowFootprintView({ symbol, timeframe, latestTick }: Props) {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [stepMultiplier, setStepMultiplier] = useState<number>(1);
  const [error, setError] = useState<string | null>(null);
  const reqSeqRef = React.useRef(0);
  const dataRef = React.useRef<any>(null);
  dataRef.current = data;

  const fetchOrderFlow = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    try {
      const current = dataRef.current;
      const baseStep =
        current?.step && stepMultiplier === 1
          ? undefined
          : current?.step
            ? (current.step / (current._mult || 1)) * stepMultiplier
            : undefined;
      const res = await api.getOrderFlow(symbol, timeframe, baseStep, 10);
      if (seq !== reqSeqRef.current) return;
      setData({ ...res, _mult: stepMultiplier });
      setError(null);
    } catch (err: any) {
      if (seq !== reqSeqRef.current) return;
      setError(err?.message || "Failed to load Order Flow data");
    } finally {
      if (seq === reqSeqRef.current) {
        setLoading(false);
      }
    }
  }, [symbol, timeframe, stepMultiplier]);

  useEffect(() => {
    setLoading(true);
    fetchOrderFlow();
    const timer = setInterval(fetchOrderFlow, 2500);
    return () => clearInterval(timer);
  }, [fetchOrderFlow]);

  if (loading && !data) {
    return (
      <div className="flex-1 flex items-center justify-center bg-[#090d14] text-xs text-[#8492a6]">
        <RefreshCw className="w-4 h-4 animate-spin mr-2" />
        Connecting live Footprint &amp; L2 Order Book for {symbol}...
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex-1 flex items-center justify-center bg-[#090d14] p-6 text-xs text-red-400">
        {error}
      </div>
    );
  }

  if (data && !data.supported) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center bg-[#090d14] p-6 text-center space-y-2">
        <AlertTriangle className="w-7 h-7 text-amber-400" />
        <div className="text-sm font-semibold text-white">
          Order Flow Footprint Not Available for {symbol}
        </div>
        <p className="text-xs text-[#8492a6] max-w-md">{data.reason}</p>
        <p className="text-[11px] text-terminal-accent">
          Switch to any Crypto pair (e.g. BTC-USD, ETH-USD, SOL-USD) for live exact Buy/Sell Footprint &amp; L2 Liquidity.
        </p>
      </div>
    );
  }

  const candles: any[] = data?.candles || [];
  const book = data?.order_book || { bids: [], asks: [], bid_total: 0, ask_total: 0, imbalance_pct: 0 };
  const lastCandle = candles[candles.length - 1];
  const maxBid = Math.max(...(book.bids || []).map((b: any) => b.size), 0.0001);
  const maxAsk = Math.max(...(book.asks || []).map((a: any) => a.size), 0.0001);

  return (
    <div className="flex-1 flex flex-col bg-[#090d14] overflow-hidden text-xs">
      {/* Order Flow Header Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-1.5 border-b border-[#1e293b] bg-[#0d121b]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 font-mono text-[10px] border border-emerald-500/30">
            <Activity className="w-3 h-3" />
            {data?.source || "LIVE ORDER FLOW"}
          </span>
          <span className="text-[11px] text-[#8492a6] font-mono">
            {data?.trades_buffered ?? 0} live trades · Step: {data?.step}
          </span>
          <div className="flex items-center gap-1 ml-1">
            {[0.5, 1, 2, 5].map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setStepMultiplier(m)}
                className={`px-1.5 py-0.5 rounded text-[10px] font-mono border ${
                  stepMultiplier === m
                    ? "bg-terminal-accent border-terminal-accent text-white"
                    : "bg-[#141b29] border-[#1e293b] text-[#8492a6] hover:text-white"
                }`}
              >
                {m}x
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 font-mono text-[11px]">
          <span>
            Delta:{" "}
            <strong className={(lastCandle?.delta ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}>
              {(lastCandle?.delta ?? 0) >= 0 ? "+" : ""}
              {Number(lastCandle?.delta ?? 0).toFixed(3)}
            </strong>
          </span>
          <span>
            CVD:{" "}
            <strong className={(lastCandle?.cvd ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}>
              {(lastCandle?.cvd ?? 0) >= 0 ? "+" : ""}
              {Number(lastCandle?.cvd ?? 0).toFixed(3)}
            </strong>
          </span>
          <span>
            Book Imb:{" "}
            <strong className={book.imbalance_pct >= 0 ? "text-emerald-400" : "text-red-400"}>
              {book.imbalance_pct >= 0 ? "+" : ""}
              {book.imbalance_pct}%
            </strong>
          </span>
        </div>
      </div>

      {/* Main Footprint + L2 Liquidity Split */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 overflow-hidden">
        {/* Candle Footprint Grid */}
        <div className="lg:col-span-8 xl:col-span-9 overflow-x-auto overflow-y-auto p-2 border-b lg:border-b-0 lg:border-r border-[#1e293b]">
          {candles.length === 0 ? (
            <div className="h-full flex items-center justify-center text-[#8492a6]">
              Buffering live trades for {symbol} ({timeframe})...
            </div>
          ) : (
            <div className="flex items-stretch gap-2 min-w-max h-full">
              {candles.map((c) => {
                const bullish = c.close >= c.open;
                const timeStr = new Date(c.time * 1000).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                });
                const maxLvlVol = Math.max(...(c.levels || []).map((l: any) => l.total_vol), 0.0001);
                return (
                  <div
                    key={c.time}
                    className="w-44 shrink-0 rounded-lg border border-[#1e293b] bg-[#0d121b] flex flex-col overflow-hidden"
                  >
                    {/* Candle Header */}
                    <div className="px-2 py-1.5 border-b border-[#1e293b] bg-[#141b29] flex items-center justify-between font-mono text-[10px]">
                      <span className="text-white font-semibold">{timeStr}</span>
                      <span className={bullish ? "text-emerald-400" : "text-red-400"}>
                        {bullish ? "▲" : "▼"} {c.close}
                      </span>
                    </div>

                    {/* Price Levels: Sell x Buy */}
                    <div className="flex-1 overflow-y-auto divide-y divide-[#141b29] font-mono text-[10px]">
                      {(c.levels || []).slice(0, 22).map((lvl: any) => {
                        const isPoc = lvl.price === c.poc_price;
                        const fillPct = Math.min(100, (lvl.total_vol / maxLvlVol) * 100);
                        return (
                          <div
                            key={lvl.price}
                            className={`relative px-1.5 py-0.5 flex items-center justify-between ${
                              isPoc ? "ring-1 ring-inset ring-amber-400/80 bg-amber-500/10" : ""
                            }`}
                          >
                            <div
                              className="absolute inset-y-0 left-0 bg-blue-500/10 pointer-events-none"
                              style={{ width: `${fillPct}%` }}
                            />
                            <span
                              className={`relative z-10 w-12 text-right ${
                                lvl.sell_imbalance ? "text-red-300 font-bold bg-red-500/20 px-0.5 rounded" : "text-red-400"
                              }`}
                            >
                              {lvl.sell_vol.toFixed(3)}
                            </span>
                            <span className="relative z-10 text-[#8492a6] px-1">
                              {lvl.price}
                            </span>
                            <span
                              className={`relative z-10 w-12 text-left ${
                                lvl.buy_imbalance
                                  ? "text-emerald-300 font-bold bg-emerald-500/20 px-0.5 rounded"
                                  : "text-emerald-400"
                              }`}
                            >
                              {lvl.buy_vol.toFixed(3)}
                            </span>
                          </div>
                        );
                      })}
                    </div>

                    {/* Candle Footer: Buy / Sell / Delta */}
                    <div className="px-2 py-1 border-t border-[#1e293b] bg-[#141b29] font-mono text-[10px] space-y-0.5">
                      <div className="flex justify-between">
                        <span className="text-red-400">S:{c.sell_vol.toFixed(2)}</span>
                        <span className="text-emerald-400">B:{c.buy_vol.toFixed(2)}</span>
                      </div>
                      <div className="flex justify-between text-[#8492a6]">
                        <span>Δ {c.delta >= 0 ? "+" : ""}{c.delta.toFixed(2)}</span>
                        <span>{c.trades_count}t</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Live L2 Order Book Liquidity (DOM) */}
        <div className="lg:col-span-4 xl:col-span-3 flex flex-col overflow-hidden bg-[#0b1019]">
          <div className="px-2.5 py-1.5 border-b border-[#1e293b] flex flex-wrap items-center justify-between gap-1 text-[11px] font-semibold text-white">
            <span className="flex items-center gap-1 shrink-0">
              <Layers className="w-3.5 h-3.5 text-terminal-accent" />
              L2 Liquidity (DOM)
            </span>
            <span className="text-[10px] font-mono text-[#8492a6]">
              B {Number(book.bid_total || 0).toFixed(2)} / A {Number(book.ask_total || 0).toFixed(2)}
            </span>
          </div>

          <div className="flex-1 overflow-y-auto p-1.5 space-y-1 font-mono text-[10px]">
            {/* Asks (reverse so lowest ask is right above spread) */}
            <div className="space-y-0.5">
              {[...(book.asks || [])].slice(0, 10).reverse().map((a: any) => (
                <div key={`ask-${a.price}`} className="relative flex items-center justify-between px-1.5 py-0.5 rounded">
                  <div
                    className="absolute inset-y-0 right-0 bg-red-500/15 rounded"
                    style={{ width: `${Math.min(100, (a.size / maxAsk) * 100)}%` }}
                  />
                  <span className="relative z-10 text-red-400">{a.price}</span>
                  <span className="relative z-10 text-white flex items-center gap-1">
                    {a.is_wall && (
                      <span className="px-1 rounded bg-amber-500/20 text-amber-300 text-[9px]">WALL</span>
                    )}
                    {a.size}
                  </span>
                </div>
              ))}
            </div>

            {/* Live Mid / Last Price Divider */}
            <div className="my-1 px-2 py-1 rounded bg-[#141b29] border border-[#1e293b] flex items-center justify-between text-[11px]">
              <span className="text-[#8492a6]">L2 MID / LAST</span>
              <span className="text-white font-bold">
                {book.bids?.[0]?.price && book.asks?.[0]?.price
                  ? ((book.bids[0].price + book.asks[0].price) / 2).toFixed(2)
                  : latestTick?.price ?? lastCandle?.close ?? "—"}
              </span>
            </div>

            {/* Bids */}
            <div className="space-y-0.5">
              {(book.bids || []).slice(0, 10).map((b: any) => (
                <div key={`bid-${b.price}`} className="relative flex items-center justify-between px-1.5 py-0.5 rounded">
                  <div
                    className="absolute inset-y-0 right-0 bg-emerald-500/15 rounded"
                    style={{ width: `${Math.min(100, (b.size / maxBid) * 100)}%` }}
                  />
                  <span className="relative z-10 text-emerald-400">{b.price}</span>
                  <span className="relative z-10 text-white flex items-center gap-1">
                    {b.is_wall && (
                      <span className="px-1 rounded bg-amber-500/20 text-amber-300 text-[9px]">WALL</span>
                    )}
                    {b.size}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
