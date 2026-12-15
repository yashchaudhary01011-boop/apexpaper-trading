"use client";

import React, { useState } from "react";
import {
  Activity,
  Bot,
  CheckCircle2,
  Compass,
  FlaskConical,
  Layers,
  ShieldCheck,
  Wallet,
  X,
} from "lucide-react";

interface Props {
  onComplete: () => void;
  onSkip: () => void;
  onNavigateTarget: (target: "markets" | "trade" | "apexpilot" | "analytics") => void;
}

const STEPS = [
  {
    title: "Welcome to ApexPaper",
    icon: ShieldCheck,
    color: "text-terminal-accent",
    badge: "Step 1 of 7 · Welcome",
    body: "ApexPaper is a friendly place to learn trading, test strategies, and try automated bots — without risking real money.",
    tip: "Everything here uses virtual money only.",
    target: null as null | "markets" | "trade" | "apexpilot" | "analytics",
    cta: null as string | null,
  },
  {
    title: "100% Virtual Paper Trading",
    icon: Activity,
    color: "text-emerald-400",
    badge: "Step 2 of 7 · Safe Practice",
    body: "Every buy, sell, and bot trade runs in PAPER_TRADING mode. Real-money broker execution is turned off so you can experiment freely.",
    tip: "Look for the VIRTUAL MONEY badge in the top bar anytime.",
    target: null,
    cta: null,
  },
  {
    title: "Your $100,000 Virtual Balance",
    icon: Wallet,
    color: "text-amber-400",
    badge: "Step 3 of 7 · Virtual Funds",
    body: "You start with $100,000 in virtual funds. You can reset your virtual balance anytime in Portfolio if you want a fresh start.",
    tip: "Explore live prices across Crypto, Indian stocks, Gold, and Forex in Markets.",
    target: "markets" as const,
    cta: "Explore Markets",
  },
  {
    title: "How Trading Strategies Work",
    icon: Compass,
    color: "text-cyan-400",
    badge: "Step 4 of 7 · Strategies",
    body: "A strategy is simply a rule that says: 'Buy when X happens, sell when Y happens, and protect my money with a Stop-Loss.'",
    tip: "You can switch between Beginner Mode and Advanced Mode in the top bar anytime.",
    target: null,
    cta: null,
  },
  {
    title: "Create Your First Strategy",
    icon: Layers,
    color: "text-purple-400",
    badge: "Step 5 of 7 · Strategy Builder",
    body: "Use the Strategy Builder to describe an idea in plain English, pick a starter template, or use the Visual Builder.",
    tip: "Python Code Lab is also available for advanced users.",
    target: "apexpilot" as const,
    cta: "Try AI & Builders",
  },
  {
    title: "Test It on Past Market Data",
    icon: FlaskConical,
    color: "text-terminal-accent",
    badge: "Step 6 of 7 · Backtesting",
    body: "Click 'Test My Strategy' in Backtesting to see how your rules behaved on historical prices before turning on a bot.",
    tip: "Past results do not guarantee future profits.",
    target: null,
    cta: null,
  },
  {
    title: "Start a Paper Trading Bot",
    icon: Bot,
    color: "text-emerald-400",
    badge: "Step 7 of 7 · Paper Bots",
    body: "Once you approve a strategy, you can start a Paper Bot on any timeframe (1m–1d) and pause or stop it anytime with one click.",
    tip: "You can restart this tour anytime from the Learn tab or Welcome Guide button.",
    target: "trade" as const,
    cta: "Start Exploring",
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
            aria-label="Skip welcome tour"
          >
            Skip <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#141b29] border border-[#1e293b] flex items-center justify-center shrink-0">
              <Icon className={`w-5 h-5 ${current.color}`} />
            </div>
            <h2 className="text-lg font-bold text-white">{current.title}</h2>
          </div>

          <p className="text-sm text-[#cbd5e1] leading-relaxed">{current.body}</p>

          <div className="p-3 rounded-xl bg-[#0d121b] border border-[#1e293b] text-xs text-[#94a3b8]">
            <strong className="text-white">Tip:</strong> {current.tip}
          </div>

          <div className="flex items-center gap-1.5 pt-1">
            {STEPS.map((_, idx) => (
              <div
                key={idx}
                className={`h-1.5 flex-1 rounded-full ${
                  idx <= step ? "bg-terminal-accent" : "bg-[#1e293b]"
                }`}
              />
            ))}
          </div>
        </div>

        <div className="px-5 py-3.5 border-t border-terminal-border bg-terminal-bg/40 flex items-center justify-between gap-2">
          <button
            type="button"
            disabled={step === 0}
            onClick={() => setStep((s) => Math.max(0, s - 1))}
            className="px-3 py-1.5 rounded-lg bg-[#141b29] disabled:opacity-40 text-xs text-white"
          >
            Back
          </button>
          <div className="flex items-center gap-2">
            {current.target && current.cta && (
              <button
                type="button"
                onClick={() => {
                  onNavigateTarget(current.target!);
                  onComplete();
                }}
                className="px-3 py-1.5 rounded-lg bg-[#1b2436] hover:bg-[#253147] border border-[#334155] text-xs font-semibold text-white"
              >
                {current.cta}
              </button>
            )}
            {step < STEPS.length - 1 ? (
              <button
                type="button"
                onClick={() => setStep((s) => s + 1)}
                className="px-4 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 text-xs font-semibold text-white"
              >
                Next
              </button>
            ) : (
              <button
                type="button"
                onClick={onComplete}
                className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold text-white inline-flex items-center gap-1"
              >
                <CheckCircle2 className="w-3.5 h-3.5" /> Get Started
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
