"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Sparkles, Send, Bot, AlertTriangle, CheckCircle2 } from "lucide-react";
import { api } from "@/lib/api";
import { EmptyState, PlannedBadge, SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface ChatMsg {
  role: "user" | "assistant";
  text: string;
  source?: string;
}

export default function ApexPilotCopilotView() {
  const [bots, setBots] = useState<any[]>([]);
  const [strategies, setStrategies] = useState<any[]>([]);
  const [selectedBotId, setSelectedBotId] = useState("");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [busy, setBusy] = useState(false);

  const loadContext = useCallback(async () => {
    try {
      const [b, s] = await Promise.all([api.getBots(), api.getStrategies()]);
      setBots(b || []);
      setStrategies(s || []);
      if (!selectedBotId && b?.length > 0) setSelectedBotId(b[0].id);
    } catch {
      // ignore transient errors
    }
  }, [selectedBotId]);

  useEffect(() => {
    loadContext();
  }, [loadContext]);

  const selectedBot = bots.find((b) => b.id === selectedBotId) || null;
  const selectedStrategy = selectedBot
    ? strategies.find((s) => s.id === selectedBot.strategy_id) || null
    : strategies[0] || null;

  const quickPrompts = [
    "Why did the bot enter the last trade?",
    "Why did it skip or reject a trade?",
    "Which pairs perform best?",
    "Explain last 10 trades",
    "Is this strategy overfitted or weak?",
    "Explain this strategy in Hindi / Hinglish",
  ];

  const handleAsk = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q || !selectedBotId) return;
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    if (!qText) setQuestion("");
    setBusy(true);
    try {
      const resp = await api.askBotAssistant(selectedBotId, q);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: resp.answer || "No answer returned.",
          source: "Grounded DB Records (BotSignal / Trade / BacktestRun)",
        },
      ]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: err?.message || "Failed to query ApexPilot assistant." },
      ]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <SurfaceCard>
        <SectionHeader
          title="ApexPilot AI Copilot"
          subtitle="Strictly grounded in actual strategy configs, backtests, signals, and closed trades — never invents stats"
          badge={<StatusBadge label="Grounded AI" tone="accent" />}
          right={
            <select
              value={selectedBotId}
              onChange={(e) => setSelectedBotId(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white"
            >
              {bots.length === 0 && <option value="">No bots available</option>}
              {bots.map((b) => (
                <option key={b.id} value={b.id}>
                  Bot: {b.name} ({b.status})
                </option>
              ))}
            </select>
          }
        />
      </SurfaceCard>

      {bots.length === 0 ? (
        <EmptyState
          icon={<Bot className="w-8 h-8" />}
          title="Create a Bot to Chat with ApexPilot Copilot"
          description="ApexPilot Copilot answers questions directly from a bot's real signal history, trades, and backtest diagnostics."
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Chat Panel */}
          <SurfaceCard className="lg:col-span-7 flex flex-col h-[520px]">
            <div className="flex flex-wrap gap-1.5 pb-3 border-b border-[#1e293b]">
              {quickPrompts.map((qp) => (
                <button
                  key={qp}
                  type="button"
                  disabled={busy}
                  onClick={() => handleAsk(qp)}
                  className="px-2.5 py-1 rounded-md bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-[11px] text-[#cbd5e1]"
                >
                  {qp}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-y-auto py-3 space-y-3">
              {messages.length === 0 ? (
                <div className="text-xs text-[#8492a6] text-center py-12">
                  Ask a question or click a prompt above to inspect actual bot execution &amp; strategy logic.
                </div>
              ) : (
                messages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`p-3 rounded-xl text-xs ${
                      m.role === "user"
                        ? "bg-terminal-accent/15 border border-terminal-accent/30 text-white ml-8"
                        : "bg-[#141b29] border border-[#1e293b] text-[#e8eef7] mr-8"
                    }`}
                  >
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold text-[10px] uppercase tracking-wider text-[#8492a6]">
                        {m.role === "user" ? "You" : "ApexPilot Copilot"}
                      </span>
                      {m.source && <span className="text-[10px] text-emerald-400">{m.source}</span>}
                    </div>
                    <p className="leading-relaxed whitespace-pre-wrap">{m.text}</p>
                  </div>
                ))
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleAsk();
              }}
              className="pt-3 border-t border-[#1e293b] flex gap-2"
            >
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask why a trade entered, was skipped, or how pairs performed..."
                className="flex-1 px-3 py-2 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white focus:outline-none focus:border-terminal-accent"
              />
              <button
                type="submit"
                disabled={busy || !question.trim()}
                className="px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5"
              >
                <Send className="w-3.5 h-3.5" />
                Ask
              </button>
            </form>
          </SurfaceCard>

          {/* Strategy Explanation & Recommendations */}
          <div className="lg:col-span-5 space-y-4">
            <SurfaceCard className="space-y-2.5">
              <SectionHeader title="Strategy Explanation" badge={<StatusBadge label="Verified Config" tone="bull" />} />
              {selectedStrategy ? (
                <div className="text-xs space-y-2 text-[#cbd5e1]">
                  <div className="font-semibold text-white">{selectedStrategy.name}</div>
                  <p>{selectedStrategy.explanation_en || selectedStrategy.description}</p>
                  {selectedStrategy.explanation_hi && (
                    <p className="text-[#8492a6] border-t border-[#1e293b] pt-2">
                      {selectedStrategy.explanation_hi}
                    </p>
                  )}
                </div>
              ) : (
                <div className="text-xs text-[#8492a6]">No strategy linked.</div>
              )}
            </SurfaceCard>

            <SurfaceCard className="space-y-2.5">
              <SectionHeader
                title="AI Recommendations"
                badge={<PlannedBadge label="Awaiting V2 Phase 6" />}
              />
              <div className="p-3 rounded-lg bg-[#141b29] border border-[#1e293b] text-xs text-[#8492a6] flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 text-terminal-warn shrink-0 mt-0.5" />
                <span>
                  Structured recommendation cards with Accept / Reject patch persistence (`AIRecommendation` model)
                  are planned for V2 Phase 6. AI never modifies active strategies automatically.
                </span>
              </div>
            </SurfaceCard>
          </div>
        </div>
      )}
    </div>
  );
}
