"use client";

import React, { useState } from "react";
import { Activity, Bot, CandlestickChart, CheckCircle2, Compass, ShieldCheck, X } from "lucide-react";

interface Props {
  onComplete: () => void;
  onSkip: () => void;
  onNavigateTarget: (target: "markets" | "trade" | "apexpilot" | "analytics") => void;
}

const STEPS = [
  {
    title: "Welcome to ApexPaper Closed Beta",
    icon: ShieldCheck,
    color: "text-terminal-accent",
    badge: "Step 1 of 4 · Demo Account",
    body: "You start with $100,000 in virtual paper funds. Every order simulates real Bid/Ask spreads, slippage, fees, and margin — with zero real-money risk.",
    tip: "Watch feed badges honestly: LIVE (real-time crypto), DELAYED (FX/global futures), DERIVED (INR MCX), and MARKET CLOSED.",
    target: null as null | "markets" | "trade" | "apexpilot" | "analytics",
    cta: null as string | null,
  },
  {
    title: "Explore Markets & Pro Charts",
    icon: Compass,
    color: "text-emerald-400",
    badge: "Step 2 of 4 · Charts",
    body: "Browse 36 symbols across Crypto, NSE/BSE, MCX, and Forex. Tap any symbol to load TradingView candlesticks, timeframes (1m–1d), EMA/RSI/MACD indicators, and drawing tools.",
    tip: "Your chart drawings auto-save per symbol.",
    target: "markets" as const,
    cta: "Open Markets",
  },
  {
    title: "Place Your First Paper Trade",
    icon: CandlestickChart,
    color: "text-amber-400",
    badge: "Step 3 of 4 · Execution",
    body: "Use BUY / LONG or SELL / SHORT in the Order Ticket to place Market, Limit, Stop, or Stop-Limit orders with Stop Loss, Take Profit, and % Risk position sizing.",
    tip: "Monitor live uPnL, Liquidation Price, and 1-tap Close in Positions.",
    target: "trade" as const,
    cta: "Go to Trade Chart",
  },
  {
    title: "ApexPilot AI & Analytics",
    icon: Bot,
    color: "text-purple-400",
    badge: "Step 4 of 4 · AI & Journal",
    body: "Describe a strategy in plain English or Hinglish, run genuine historical backtests, activate automated paper bots, and track your Win Rate & R-Multiple in Analytics.",
    tip: "Use the Feedback button in the top bar anytime to report bugs or suggest features.",
    target: "apexpilot" as const,
    cta: "Explore ApexPilot AI",
  },
];

export default function OnboardingTour({ onComplete, onSkip, onNavigateTarget }: Props) {
  const [step, setStep] = useState(0);
  const current = STEPS[step];
  const Icon = current.icon;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-terminal-panel border border-terminal-border rounded-2xl shadow-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-terminal-border flex items-center justify-between bg-terminal-bg/60">
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4 text-terminal-accent" />
            <span className="text-xs font-bold uppercase tracking-wider text-terminal-accent">
              {current.badge}
            </span>
          </div>
          <button
            type="button"
            onClick={onSkip}
            className="text-xs text-terminal-muted hover:text-white inline-flex items-center gap-1"
          >
            <span>Skip</span>
            <X className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-terminal-bg border border-terminal-border flex items-center justify-center shrink-0">
              <Icon className={`w-5 h-5 ${current.color}`} />
            </div>
            <h3 className="text-base font-bold text-white">{current.title}</h3>
          </div>

          <p className="text-xs text-terminal-text leading-relaxed">{current.body}</p>

          <div className="p-3 rounded-lg bg-terminal-bg border border-terminal-border/70 text-[11px] text-terminal-muted">
            <strong className="text-white">Tip:</strong> {current.tip}
          </div>

          {/* Step Dots */}
          <div className="flex items-center justify-center gap-1.5 pt-1">
            {STEPS.map((_, idx) => (
              <span
                key={idx}
                className={`h-1.5 rounded-full transition-all ${
                  idx === step ? "w-6 bg-terminal-accent" : "w-1.5 bg-terminal-border"
                }`}
              />
            ))}
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-terminal-border bg-terminal-bg/40 flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => (step > 0 ? setStep(step - 1) : onSkip())}
            className="px-3 py-1.5 rounded-lg text-xs text-terminal-muted hover:text-white border border-terminal-border"
          >
            {step > 0 ? "Back" : "Skip Tour"}
          </button>

          <div className="flex items-center gap-2">
            {current.target && current.cta && (
              <button
                type="button"
                onClick={() => {
                  onNavigateTarget(current.target!);
                  if (step === STEPS.length - 1) onComplete();
                  else setStep(step + 1);
                }}
                className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-terminal-bg border border-terminal-accent/50 text-terminal-accent hover:bg-terminal-accent/10"
              >
                {current.cta}
              </button>
            )}
            <button
              type="button"
              onClick={() => (step < STEPS.length - 1 ? setStep(step + 1) : onComplete())}
              className="px-4 py-1.5 rounded-lg text-xs font-bold bg-terminal-accent hover:bg-blue-600 text-white inline-flex items-center gap-1"
            >
              {step === STEPS.length - 1 ? (
                <>
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>Start Trading</span>
                </>
              ) : (
                <span>Next</span>
              )}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
