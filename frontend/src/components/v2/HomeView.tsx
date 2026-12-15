"use client";

import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Bot,
  CandlestickChart,
  CheckCircle2,
  Circle,
  Compass,
  FlaskConical,
  Layers,
  Sparkles,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { api } from "@/lib/api";
import { Instrument, MarketTick, Position, TradingAccount } from "@/types/trading";
import { HelpTooltip } from "@/components/ui/BeginnerUI";
import { SectionHeader, StatTile, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  activeAccount: TradingAccount | null;
  liveEquity: number;
  dailyPnl: number;
  positions: Position[];
  instruments: Instrument[];
  ticks: Record<string, MarketTick>;
  isBeginner: boolean;
  onNavigate: (target: string) => void;
  onSelectSymbolAndTrade: (symbol: string) => void;
}

export default function HomeView({
  activeAccount,
  liveEquity,
  dailyPnl,
  positions,
  instruments,
  ticks,
  isBeginner,
  onNavigate,
  onSelectSymbolAndTrade,
}: Props) {
  const [strategies, setStrategies] = useState<any[]>([]);
  const [bots, setBots] = useState<any[]>([]);
  const [backtests, setBacktests] = useState<any[]>([]);
  const [exploredMarkets, setExploredMarkets] = useState(false);

  useEffect(() => {
    try {
      setExploredMarkets(localStorage.getItem("apexpaper_explored_markets") === "1");
    } catch {
      // ignore
    }
    Promise.all([
      api.getStrategies().catch(() => []),
      api.getBots().catch(() => []),
      api.getBacktests().catch(() => []),
    ]).then(([s, b, bt]) => {
      setStrategies(s || []);
      setBots(b || []);
      setBacktests(bt || []);
    });
  }, []);

  const activeBots = bots.filter((b) => b.status === "ACTIVE").length;
  const initialBal = activeAccount?.initial_balance || 100000;
  const overallReturnPct = initialBal > 0 ? ((liveEquity - initialBal) / initialBal) * 100 : 0;

  const steps = [
    {
      id: "markets",
      title: "Step 1: Explore the market",
      desc: "See live prices for Bitcoin, Gold, Nifty 50, and stocks.",
      done: exploredMarkets || positions.length > 0,
      cta: "Open Markets",
    },
    {
      id: "strategy_builder",
      title: "Step 2: Create your first strategy",
      desc: "Tell ApexPaper when to buy and sell in plain English.",
      done: strategies.length > 0,
      cta: "Build Strategy",
    },
    {
      id: "backtesting",
      title: "Step 3: Test your strategy",
      desc: "Run it on past market data before turning on any bot.",
      done: backtests.length > 0,
      cta: "Test Strategy",
    },
    {
      id: "bots",
      title: "Step 4: Start your first paper trading bot",
      desc: "Let your approved strategy trade automatically with virtual money.",
      done: activeBots > 0 || bots.length > 0,
      cta: "Open My Bots",
    },
  ];
  const completedCount = steps.filter((s) => s.done).length;

  const featuredSymbols = ["BTC-USD", "ETH-USD", "NIFTY50", "GOLD-MCX"];
  const featured = featuredSymbols
    .map((sym) => instruments.find((i) => i.symbol === sym))
    .filter(Boolean) as Instrument[];

  return (
    <div className="p-4 lg:p-6 h-full overflow-y-auto space-y-5 max-w-6xl mx-auto">
      {/* Welcome Banner */}
      <SurfaceCard className="bg-gradient-to-r from-[#0f172a] to-[#111827] border-[#1e293b]">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2">
              <StatusBadge label="VIRTUAL MONEY ONLY · $0 REAL RISK" tone="accent" />
              <StatusBadge label={isBeginner ? "Beginner Mode" : "Advanced Mode"} tone="bull" />
            </div>
            <h1 className="text-xl lg:text-2xl font-bold text-white tracking-tight">
              Welcome to ApexPaper
            </h1>
            <p className="text-sm text-[#94a3b8]">
              Practice trading, test ideas on past market data, and run automated paper bots safely with virtual funds.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => onNavigate("strategy_builder")}
              className="px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Layers className="w-4 h-4" /> Create Strategy
            </button>
            <button
              type="button"
              onClick={() => onNavigate("paper_trading")}
              className="px-4 py-2 rounded-lg bg-[#1b2436] hover:bg-[#253147] border border-[#334155] text-white text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <CandlestickChart className="w-4 h-4" /> Practice Trading
            </button>
            <button
              type="button"
              onClick={() => onNavigate("copilot")}
              className="px-4 py-2 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-xs font-semibold inline-flex items-center gap-1.5"
            >
              <Sparkles className="w-4 h-4" /> Ask AI Copilot
            </button>
          </div>
        </div>
      </SurfaceCard>

      {/* 6 Simple Dashboard Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatTile
          label="My Virtual Balance"
          value={`$${liveEquity.toLocaleString(undefined, { maximumFractionDigits: 2 })}`}
          tone="accent"
        />
        <StatTile
          label="Today's Profit / Loss"
          value={`${dailyPnl >= 0 ? "+" : ""}$${dailyPnl.toFixed(2)}`}
          tone={dailyPnl >= 0 ? "bull" : "bear"}
        />
        <StatTile label="Active Bots" value={String(activeBots)} tone={activeBots > 0 ? "bull" : "neutral"} />
        <StatTile label="Open Trades" value={String(positions.length)} />
        <StatTile label="Total Strategies" value={String(strategies.length)} />
        <StatTile
          label="Overall Performance"
          value={`${overallReturnPct >= 0 ? "+" : ""}${overallReturnPct.toFixed(2)}%`}
          tone={overallReturnPct >= 0 ? "bull" : "bear"}
        />
      </div>

      {/* Start Here Guided Progress */}
      <SurfaceCard className="space-y-4">
        <SectionHeader
          title="Start Here — Your 4-Step Trading Journey"
          subtitle={`Completed ${completedCount} of 4 steps · Go at your own pace`}
          badge={<StatusBadge label={`${Math.round((completedCount / 4) * 100)}% Complete`} tone={completedCount === 4 ? "bull" : "accent"} />}
        />
        <div className="w-full h-2 rounded-full bg-[#080b11] overflow-hidden">
          <div
            className="h-full bg-terminal-accent transition-all duration-300"
            style={{ width: `${(completedCount / 4) * 100}%` }}
          />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
          {steps.map((st) => (
            <div
              key={st.id}
              className={`p-3.5 rounded-xl border flex flex-col justify-between space-y-3 ${
                st.done ? "bg-emerald-500/5 border-emerald-500/30" : "bg-[#0d121b] border-[#1e293b]"
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-white">
                  {st.done ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  ) : (
                    <Circle className="w-4 h-4 text-[#64748b] shrink-0" />
                  )}
                  <span>{st.title}</span>
                </div>
                <p className="text-xs text-[#94a3b8] leading-relaxed">{st.desc}</p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate(st.id)}
                className="w-full py-1.5 px-3 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-xs font-semibold text-white inline-flex items-center justify-center gap-1"
              >
                {st.cta} <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      </SurfaceCard>

      {/* What is happening in the market? */}
      <SurfaceCard className="space-y-3">
        <SectionHeader
          title="What Is Happening in the Market?"
          subtitle="Live snapshot of popular markets — Crypto updates 24/7; stocks/commodities show delayed or derived prices when closed"
          right={
            <button
              type="button"
              onClick={() => onNavigate("markets")}
              className="text-xs text-terminal-accent hover:underline inline-flex items-center gap-1"
            >
              See all {instruments.length} markets <ArrowRight className="w-3.5 h-3.5" />
            </button>
          }
        />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {featured.map((inst) => {
            const t = ticks[inst.symbol] || inst.tick;
            const chg = t?.change_24h_pct ?? 0;
            return (
              <div
                key={inst.symbol}
                onClick={() => onSelectSymbolAndTrade(inst.symbol)}
                className="cursor-pointer p-3.5 rounded-xl bg-[#0d121b] hover:bg-[#141b29] border border-[#1e293b] hover:border-terminal-accent/50 transition space-y-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold text-white">{inst.symbol}</span>
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#141b29] text-[#94a3b8] uppercase">
                    {t?.feed_status || inst.asset_class}
                  </span>
                </div>
                <div className="text-xs text-[#94a3b8] truncate">{inst.name}</div>
                <div className="flex items-center justify-between pt-1 font-mono">
                  <span className="text-sm font-bold text-white">
                    {t ? `${inst.quote_asset === "INR" ? "₹" : "$"}${t.price.toLocaleString()}` : "Loading..."}
                  </span>
                  <span className={`text-xs font-semibold ${chg >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                    {chg >= 0 ? "+" : ""}
                    {chg.toFixed(2)}%
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </SurfaceCard>
    </div>
  );
}
