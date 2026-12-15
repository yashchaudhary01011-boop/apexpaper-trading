"use client";

import React, { useEffect, useState } from "react";
import { Command, Sparkles, ArrowRight, X, AlertCircle } from "lucide-react";
import { api } from "@/lib/api";
import { Instrument } from "@/types/trading";

export type V2NavTab =
  | "home"
  | "markets"
  | "my_strategies"
  | "terminal"
  | "strategy_lab"
  | "backtest"
  | "bots"
  | "copilot"
  | "analytics"
  | "journal"
  | "marketplace"
  | "learn"
  | "settings";

interface Props {
  instruments: Instrument[];
  onNavigate: (tab: V2NavTab) => void;
  onSelectSymbol: (symbol: string) => void;
  onPrefillStrategyPrompt: (prompt: string) => void;
}

export default function GlobalCommandBar({
  instruments,
  onNavigate,
  onSelectSymbol,
  onPrefillStrategyPrompt,
}: Props) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ title: string; body: string } | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const examples = [
    "Create an EMA crossover strategy for BTC on 15m",
    "Show my best-performing bot",
    "Explain why my last signal was rejected",
    "Backtest RSI strategy on NIFTY",
  ];

  const handleRun = async (text: string) => {
    const cmd = text.trim();
    if (!cmd) return;
    const low = cmd.toLowerCase();
    setResult(null);

    // 1. Direct symbol jump if matches instrument
    const matchedInst = instruments.find(
      (i) => i.symbol.toLowerCase() === low || i.name.toLowerCase() === low
    );
    if (matchedInst) {
      onSelectSymbol(matchedInst.symbol);
      onNavigate("terminal");
      setOpen(false);
      return;
    }

    // 2. Strategy creation prompt -> route to Strategy Lab + real parse API
    if (low.includes("create") || low.includes("strategy") || low.includes("ema") || low.includes("rsi")) {
      if (low.includes("backtest")) {
        onNavigate("backtest");
        setOpen(false);
        return;
      }
      onPrefillStrategyPrompt(cmd);
      onNavigate("strategy_lab");
      setOpen(false);
      return;
    }

    // 3. Bot performance / rejected signal -> query real backend bots + assistant
    if (low.includes("bot") || low.includes("signal") || low.includes("reject")) {
      setBusy(true);
      try {
        const bots = await api.getBots();
        if (!bots || bots.length === 0) {
          setResult({
            title: "No Bots Found",
            body: "You have not created any trading bots yet. Open Strategy Lab or Bot Control Center to create one.",
          });
        } else {
          const resp = await api.askBotAssistant(bots[0].id, cmd);
          setResult({
            title: `Bot: ${bots[0].name}`,
            body: resp.answer || "No answer returned from assistant.",
          });
        }
      } catch (err: any) {
        setResult({
          title: "Assistant Request Failed",
          body: err?.message || "Unable to query bot assistant.",
        });
      } finally {
        setBusy(false);
      }
      return;
    }

    // 4. Navigation shortcuts
    if (low.includes("analytic")) {
      onNavigate("analytics");
      setOpen(false);
      return;
    }
    if (low.includes("journal")) {
      onNavigate("journal");
      setOpen(false);
      return;
    }
    if (low.includes("market")) {
      onNavigate("marketplace");
      setOpen(false);
      return;
    }

    setResult({
      title: "Command Not Matched",
      body: "Try a symbol (e.g. BTC-USD), a strategy prompt (e.g. Create EMA crossover on 15m), or ask about your bots/signals.",
    });
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden 2xl:flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-xs text-[#8492a6] hover:text-white transition min-w-[200px] justify-between shrink-0"
        title="Open AI Command Bar (Ctrl+K)"
      >
        <span className="flex items-center gap-2 truncate">
          <Sparkles className="w-3.5 h-3.5 text-terminal-accent shrink-0" />
          <span className="truncate">Ask ApexPilot...</span>
        </span>
        <kbd className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#080b11] border border-[#1e293b] text-[#8492a6] shrink-0">
          ⌘K
        </kbd>
      </button>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="hidden lg:flex 2xl:hidden items-center justify-center p-1.5 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-terminal-accent shrink-0"
        title="Open AI Command Bar (Ctrl+K)"
      >
        <Sparkles className="w-3.5 h-3.5" />
      </button>

      {open && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-start justify-center pt-20 px-4">
          <div className="w-full max-w-2xl bg-[#0f141e] border border-[#334155] rounded-2xl shadow-2xl overflow-hidden">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleRun(query);
              }}
              className="flex items-center gap-3 px-4 py-3 border-b border-[#1e293b]"
            >
              <Command className="w-4 h-4 text-terminal-accent shrink-0" />
              <input
                autoFocus
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ask ApexPilot, parse a strategy, or jump to BTC-USD / NIFTY50..."
                className="flex-1 bg-transparent text-sm text-white placeholder-[#8492a6] focus:outline-none"
              />
              <button
                type="submit"
                disabled={busy}
                className="px-3 py-1 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white text-xs font-semibold flex items-center gap-1 disabled:opacity-50"
              >
                {busy ? "Running..." : "Run"}
                <ArrowRight className="w-3 h-3" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1 rounded-lg text-[#8492a6] hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </form>

            <div className="p-4 space-y-3 max-h-[60vh] overflow-y-auto">
              {result && (
                <div className="bg-[#141b29] border border-blue-500/30 rounded-xl p-3.5 text-xs space-y-1">
                  <div className="font-semibold text-white flex items-center gap-1.5">
                    <AlertCircle className="w-3.5 h-3.5 text-terminal-accent" />
                    {result.title}
                  </div>
                  <p className="text-[#cbd5e1] leading-relaxed">{result.body}</p>
                </div>
              )}

              <div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8492a6] mb-2">
                  Supported Commands
                </div>
                <div className="grid sm:grid-cols-2 gap-2">
                  {examples.map((ex) => (
                    <button
                      key={ex}
                      type="button"
                      onClick={() => {
                        setQuery(ex);
                        handleRun(ex);
                      }}
                      className="text-left px-3 py-2 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-xs text-[#cbd5e1] transition"
                    >
                      {ex}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
