"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Sparkles, Send, CheckCircle2, XCircle, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { SectionHeader, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

interface ChatMsg {
  role: "user" | "assistant";
  text: string;
  data_sources?: string[];
  facts?: Record<string, any>;
}

export default function ApexPilotCopilotView() {
  const [bots, setBots] = useState<any[]>([]);
  const [strategies, setStrategies] = useState<any[]>([]);
  const [selectedBotId, setSelectedBotId] = useState("");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [recs, setRecs] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const [recBusy, setRecBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadContext = useCallback(async () => {
    try {
      const [b, s, hist, recRes] = await Promise.all([
        api.getBots().catch(() => []),
        api.getStrategies().catch(() => []),
        api.getCopilotHistory().catch(() => ({ messages: [] })),
        api.getCopilotRecommendations().catch(() => ({ recommendations: [] })),
      ]);
      setBots(b || []);
      setStrategies(s || []);
      setMessages(
        (hist.messages || []).map((m: any) => ({
          role: m.role,
          text: m.text,
          data_sources: m.data_sources || [],
          facts: m.facts || {},
        }))
      );
      setRecs(recRes.recommendations || []);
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
    "Show my portfolio risk & exposure",
    "Give my daily/weekly performance summary",
    "Explain latest backtest robustness & regimes",
    "Why did the bot enter the last trade?",
    "Why did it skip or reject a trade?",
    "Explain this strategy in Hindi / Hinglish",
  ];

  const handleAsk = async (qText?: string) => {
    const q = (qText ?? question).trim();
    if (!q) return;
    setError(null);
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    if (!qText) setQuestion("");
    setBusy(true);
    try {
      const resp = await api.copilotChat({
        question: q,
        ...(selectedBotId ? { bot_id: selectedBotId } : {}),
      });
      const fullText = resp.answer + (resp.suggestion ? `\n\n${resp.suggestion}` : "");
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: fullText || "No answer returned.",
          data_sources: resp.data_sources || [],
          facts: resp.facts || {},
        },
      ]);
    } catch (err: any) {
      setError(err?.message || "Failed to query ApexPilot Copilot.");
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateRecs = async () => {
    setRecBusy(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.generateCopilotRecommendations();
      const recRes = await api.getCopilotRecommendations();
      setRecs(recRes.recommendations || []);
      setNotice(
        res.generated_count > 0
          ? `Generated ${res.generated_count} evidence-based recommendation(s).`
          : "No urgent changes flagged from current backtests/risk data."
      );
    } catch (err: any) {
      setError(err?.message || "Failed to generate recommendations.");
    } finally {
      setRecBusy(false);
    }
  };

  const handleRespondRec = async (recId: string, action: "ACCEPT" | "REJECT") => {
    setRecBusy(true);
    setNotice(null);
    setError(null);
    try {
      const res = await api.respondCopilotRecommendation(recId, action);
      setRecs((prev) => prev.map((r) => (r.id === recId ? { ...r, status: res.status } : r)));
      if (action === "ACCEPT" && res.draft_version_created) {
        setNotice(`Accepted as new DRAFT v${res.draft_version_created}. Validate, backtest & approve in Strategy Lab before live paper deployment.`);
      } else {
        setNotice(`Recommendation marked ${res.status}.`);
      }
    } catch (err: any) {
      setError(err?.message || "Failed to update recommendation.");
    } finally {
      setRecBusy(false);
    }
  };

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <SurfaceCard>
        <SectionHeader
          title="ApexPilot AI Copilot"
          subtitle="Grounded in your real trades, strategies, backtests, bots & risk snapshots — facts separated from AI suggestions"
          badge={<StatusBadge label="Grounded AI" tone="accent" />}
          right={
            <select
              value={selectedBotId}
              onChange={(e) => setSelectedBotId(e.target.value)}
              className="px-3 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white"
            >
              <option value="">Portfolio-Wide Context</option>
              {bots.map((b) => (
                <option key={b.id} value={b.id}>
                  Bot: {b.name} ({b.status})
                </option>
              ))}
            </select>
          }
        />
        {error && <div className="mt-2 p-2 rounded bg-red-500/10 border border-red-500/30 text-xs text-red-300">{error}</div>}
        {notice && <div className="mt-2 p-2 rounded bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300">{notice}</div>}
      </SurfaceCard>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Contextual Chat Panel */}
        <SurfaceCard className="lg:col-span-7 flex flex-col h-[540px]">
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
                Ask about portfolio risk, backtest weaknesses, performance summaries, or bot signal decisions.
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
                  <div className="flex flex-wrap items-center justify-between gap-1 mb-1">
                    <span className="font-semibold text-[10px] uppercase tracking-wider text-[#8492a6]">
                      {m.role === "user" ? "You" : "ApexPilot Copilot"}
                    </span>
                    {m.data_sources && m.data_sources.length > 0 && (
                      <span className="text-[10px] text-emerald-400 font-mono">
                        Sources: {m.data_sources.join(", ")}
                      </span>
                    )}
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
              placeholder="Ask about risk exposure, backtests, trades, or bot signals..."
              className="flex-1 px-3 py-2 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white focus:outline-none focus:border-terminal-accent"
            />
            <button
              type="submit"
              disabled={busy || !question.trim()}
              className="px-4 py-2 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5"
            >
              <Send className="w-3.5 h-3.5" />
              {busy ? "..." : "Ask"}
            </button>
          </form>
        </SurfaceCard>

        {/* Strategy Explanation & Evidence-Based Recommendations */}
        <div className="lg:col-span-5 space-y-4">
          <SurfaceCard className="space-y-2.5">
            <SectionHeader title="Strategy Context" badge={<StatusBadge label="Verified Config" tone="bull" />} />
            {selectedStrategy ? (
              <div className="text-xs space-y-2 text-[#cbd5e1]">
                <div className="font-semibold text-white">
                  {selectedStrategy.name} (v{selectedStrategy.version} · {selectedStrategy.approval_status})
                </div>
                <p>{selectedStrategy.explanation_en || selectedStrategy.description}</p>
                {selectedStrategy.explanation_hi && (
                  <p className="text-[#8492a6] border-t border-[#1e293b] pt-2">{selectedStrategy.explanation_hi}</p>
                )}
              </div>
            ) : (
              <div className="text-xs text-[#8492a6]">No saved strategy selected yet.</div>
            )}
          </SurfaceCard>

          <SurfaceCard className="space-y-3">
            <SectionHeader
              title="Evidence-Based Recommendations"
              right={
                <button
                  type="button"
                  disabled={recBusy}
                  onClick={handleGenerateRecs}
                  className="px-2.5 py-1 rounded bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white text-[11px] font-semibold inline-flex items-center gap-1"
                >
                  <Sparkles className="w-3 h-3" />
                  {recBusy ? <RefreshCw className="w-3 h-3 animate-spin" /> : "Analyze & Suggest"}
                </button>
              }
            />
            <div className="space-y-2 max-h-72 overflow-y-auto text-xs">
              {recs.length === 0 ? (
                <div className="text-[#8492a6] py-3 text-center">
                  Click Analyze &amp; Suggest to inspect your backtests &amp; risk metrics for improvement ideas.
                </div>
              ) : (
                recs.map((r) => (
                  <div key={r.id} className="p-2.5 rounded-lg bg-[#141b29] border border-[#1e293b] space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-white">{r.title}</span>
                      <StatusBadge
                        label={r.status}
                        tone={r.status === "ACCEPTED" ? "bull" : r.status === "REJECTED" ? "bear" : "warn"}
                      />
                    </div>
                    <p className="text-[11px] text-[#cbd5e1]">{r.rationale}</p>
                    {r.status === "PENDING" && (
                      <div className="flex items-center gap-2 pt-1">
                        <button
                          type="button"
                          disabled={recBusy}
                          onClick={() => handleRespondRec(r.id, "ACCEPT")}
                          className="px-2.5 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-[11px] font-semibold inline-flex items-center gap-1"
                        >
                          <CheckCircle2 className="w-3 h-3" /> Accept as Draft
                        </button>
                        <button
                          type="button"
                          disabled={recBusy}
                          onClick={() => handleRespondRec(r.id, "REJECT")}
                          className="px-2.5 py-1 rounded bg-red-500/15 hover:bg-red-500/25 border border-red-500/30 text-red-300 text-[11px] font-semibold inline-flex items-center gap-1"
                        >
                          <XCircle className="w-3 h-3" /> Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </SurfaceCard>
        </div>
      </div>
    </div>
  );
}
