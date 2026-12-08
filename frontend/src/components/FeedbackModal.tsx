"use client";

import React, { useState } from "react";
import { Bug, HelpCircle, Lightbulb, MessageSquare, Send, Star, X } from "lucide-react";
import { api } from "@/lib/api";

interface Props {
  currentPage: string;
  lastErrorContext?: string;
  onClose: () => void;
}

export default function FeedbackModal({ currentPage, lastErrorContext = "", onClose }: Props) {
  const [category, setCategory] = useState<"bug" | "feature" | "feedback" | "support">("feedback");
  const [rating, setRating] = useState<number>(5);
  const [message, setMessage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const deviceSummary =
    typeof window !== "undefined"
      ? `${window.innerWidth}x${window.innerHeight} · ${navigator.platform || "Web"}`
      : "Web";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (message.trim().length < 3) {
      setErr("Please enter at least 3 characters.");
      return;
    }
    setSubmitting(true);
    setErr(null);
    try {
      await api.submitBetaFeedback({
        category,
        rating,
        message: message.trim(),
        page: currentPage,
        device: deviceSummary,
        error_context: lastErrorContext,
      });
      setDone(true);
    } catch (ex: any) {
      setErr(ex.message || "Failed to submit feedback");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4" onClick={onClose}>
      <div
        className="w-full max-w-md bg-terminal-panel border border-terminal-border rounded-2xl shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-4 py-3 border-b border-terminal-border flex items-center justify-between">
          <div className="font-bold text-sm text-white">Beta Feedback &amp; Support</div>
          <button type="button" onClick={onClose} className="p-1 rounded bg-terminal-bg text-terminal-muted hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        {done ? (
          <div className="p-6 text-center space-y-3">
            <div className="text-sm font-bold text-terminal-bull">Thank you for your feedback!</div>
            <p className="text-xs text-terminal-muted">
              Your report has been logged for the ApexPaper Beta team.
            </p>
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg bg-terminal-accent text-white text-xs font-bold"
            >
              Close
            </button>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="p-4 space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-1.5">
              {(
                [
                  { id: "bug", label: "Report a Bug", icon: Bug },
                  { id: "feature", label: "Suggest Feature", icon: Lightbulb },
                  { id: "feedback", label: "Rate Experience", icon: MessageSquare },
                  { id: "support", label: "Contact Support", icon: HelpCircle },
                ] as const
              ).map((c) => {
                const Icon = c.icon;
                return (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setCategory(c.id)}
                    className={`flex items-center gap-1.5 px-2.5 py-2 rounded-lg border text-left font-medium transition ${
                      category === c.id
                        ? "bg-terminal-accent/15 border-terminal-accent text-white"
                        : "bg-terminal-bg border-terminal-border text-terminal-muted hover:text-white"
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5 shrink-0" />
                    <span>{c.label}</span>
                  </button>
                );
              })}
            </div>

            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Experience Rating</label>
              <div className="flex items-center gap-1.5">
                {[1, 2, 3, 4, 5].map((n) => (
                  <button
                    key={n}
                    type="button"
                    onClick={() => setRating(n)}
                    className={`p-1.5 rounded-lg border transition ${
                      rating >= n
                        ? "bg-amber-500/15 border-amber-500/40 text-amber-400"
                        : "bg-terminal-bg border-terminal-border text-terminal-muted"
                    }`}
                  >
                    <Star className="w-4 h-4 fill-current" />
                  </button>
                ))}
              </div>
            </div>

            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Details</label>
              <textarea
                rows={4}
                required
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Describe the bug, feature idea, or support question (do not include passwords)..."
                className="w-full px-3 py-2 rounded-lg bg-terminal-bg border border-terminal-border text-white focus:outline-none focus:border-terminal-accent"
              />
            </div>

            <div className="p-2 rounded bg-terminal-bg border border-terminal-border/60 text-[10px] font-mono text-terminal-muted">
              Context attached: Page={currentPage} · Device={deviceSummary}
              {lastErrorContext ? ` · LastErr=${lastErrorContext.slice(0, 60)}` : ""}
            </div>

            {err && (
              <div className="p-2 rounded bg-red-500/10 border border-red-500/30 text-terminal-bear">{err}</div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full py-2.5 rounded-lg bg-terminal-accent hover:bg-blue-600 text-white font-bold inline-flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" />
              <span>{submitting ? "Submitting..." : "Submit Feedback"}</span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
