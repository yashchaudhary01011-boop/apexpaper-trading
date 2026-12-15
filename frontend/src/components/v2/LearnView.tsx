"use client";

import React from "react";
import { BookOpen, Compass, HelpCircle, PlayCircle, ShieldCheck, Sparkles } from "lucide-react";
import { SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface Props {
  onRestartTour: () => void;
  onNavigate: (target: string) => void;
}

const GLOSSARY = [
  {
    simple: "Biggest Drop in Account Value",
    term: "Drawdown",
    explain: "The largest percentage drop from your highest virtual balance to a lower point. Smaller is safer.",
  },
  {
    simple: "How Much Money Is at Risk",
    term: "Exposure",
    explain: "The total dollar value of all trades you currently have open across your portfolio.",
  },
  {
    simple: "Percentage of Trades That Won",
    term: "Win Rate",
    explain: "Out of all closed trades, how many ended in a virtual profit.",
  },
  {
    simple: "Test Strategy on Past Market Data",
    term: "Backtest",
    explain: "Simulates your buy and sell rules on real historical price charts to see how they behaved in the past. Past results do not guarantee future profits.",
  },
  {
    simple: "Expected vs Actual Fill Price",
    term: "Slippage",
    explain: "The tiny difference between the price you saw when clicking Buy/Sell and the simulated market price when the order filled.",
  },
  {
    simple: "A Trade That Is Currently Open",
    term: "Position",
    explain: "An active virtual trade you are currently holding until you close it or your Stop-Loss / Take-Profit triggers.",
  },
];

export default function LearnView({ onRestartTour, onNavigate }: Props) {
  return (
    <div className="p-4 lg:p-6 h-full overflow-y-auto space-y-5 max-w-5xl mx-auto">
      <SurfaceCard>
        <SectionHeader
          title="Learn Trading & ApexPaper Basics"
          subtitle="Simple explanations with zero confusing jargon"
          badge={<StatusBadge label="Beginner Friendly" tone="bull" />}
          right={
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={onRestartTour}
                className="px-3 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white text-xs font-semibold inline-flex items-center gap-1.5"
              >
                <PlayCircle className="w-3.5 h-3.5" /> Restart Welcome Tour
              </button>
              <button
                type="button"
                onClick={() => onNavigate("copilot")}
                className="px-3 py-1.5 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-white text-xs font-semibold inline-flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5 text-emerald-400" /> Ask AI Copilot
              </button>
            </div>
          }
        />
      </SurfaceCard>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
        <SurfaceCard className="space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <ShieldCheck className="w-4 h-4 text-emerald-400" /> 100% Virtual Money
          </div>
          <p className="text-[#94a3b8] leading-relaxed">
            ApexPaper is a paper trading simulator. You practice with $100,000 in virtual funds and can reset your balance anytime. Real money is never used.
          </p>
        </SurfaceCard>
        <SurfaceCard className="space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Compass className="w-4 h-4 text-terminal-accent" /> Safe Strategy Workflow
          </div>
          <p className="text-[#94a3b8] leading-relaxed">
            Every strategy follows a safe 3-step path: Build your rule → Test it on past data (Backtest) → Approve it before any Paper Bot can run it.
          </p>
        </SurfaceCard>
        <SurfaceCard className="space-y-2">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <HelpCircle className="w-4 h-4 text-amber-400" /> Two Experience Modes
          </div>
          <p className="text-[#94a3b8] leading-relaxed">
            Use <strong>Beginner Mode</strong> for guided steps and plain English, or switch to <strong>Advanced Mode</strong> in the top bar anytime for full pro controls.
          </p>
        </SurfaceCard>
      </div>

      <SurfaceCard className="space-y-3">
        <SectionHeader
          title="Plain-English Trading Dictionary"
          subtitle="Understand common trading words in 10 seconds"
        />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {GLOSSARY.map((g) => (
            <div key={g.term} className="p-3.5 rounded-xl bg-[#0d121b] border border-[#1e293b] space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-white">{g.simple}</span>
                <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#141b29] text-terminal-accent">
                  {g.term}
                </span>
              </div>
              <p className="text-xs text-[#94a3b8] leading-relaxed">{g.explain}</p>
            </div>
          ))}
        </div>
      </SurfaceCard>
    </div>
  );
}
