"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { Play, Sparkles, Terminal, AlertCircle, CheckCircle2, FileCode2 } from "lucide-react";
import { api } from "@/lib/api";

export const DEFAULT_CODE_LAB_TEMPLATE = `def generate_signal(ctx):
    """Return ('BUY' | 'SELL' | None, reason_str)."""
    ind = ctx["indicators"]
    ema_fast = ind.get("ema_fast")
    ema_slow = ind.get("ema_slow")
    prev_fast = ind.get("prev_ema_fast")
    prev_slow = ind.get("prev_ema_slow")
    rsi = ind.get("rsi")

    if None in (ema_fast, ema_slow, prev_fast, prev_slow, rsi):
        return None, "Waiting for indicator warmup"

    if prev_fast <= prev_slow and ema_fast > ema_slow and rsi > 52:
        print(f"BUY signal @ {ctx['close']} | RSI={rsi:.1f}")
        return "BUY", f"EMA cross up + RSI {rsi:.1f} > 52"

    if prev_fast >= prev_slow and ema_fast < ema_slow and rsi < 48:
        print(f"SELL signal @ {ctx['close']} | RSI={rsi:.1f}")
        return "SELL", f"EMA cross down + RSI {rsi:.1f} < 48"

    return None, "No crossover"
`;

const AUTOCOMPLETE_ITEMS = [
  { label: 'ctx["close"]', insert: 'ctx["close"]', hint: "Current bar close price" },
  { label: 'ctx["open"]', insert: 'ctx["open"]', hint: "Current bar open price" },
  { label: 'ctx["high"]', insert: 'ctx["high"]', hint: "Current bar high price" },
  { label: 'ctx["low"]', insert: 'ctx["low"]', hint: "Current bar low price" },
  { label: 'ctx["volume"]', insert: 'ctx["volume"]', hint: "Current bar volume" },
  { label: 'ctx["candles"]', insert: 'ctx["candles"]', hint: "Causal candle history list" },
  { label: 'ctx["indicators"]', insert: 'ctx["indicators"]', hint: "Precomputed EMA, RSI, ATR, BB, VWAP" },
  { label: "ta.sma(values, 20)", insert: "ta.sma(closes, 20)", hint: "Simple Moving Average" },
  { label: "ta.ema(values, 20)", insert: "ta.ema(closes, 20)", hint: "Exponential Moving Average" },
  { label: "ta.rsi(values, 14)", insert: "ta.rsi(closes, 14)", hint: "Relative Strength Index" },
  { label: "ta.cross_above(...)", insert: "ta.cross_above(prev_a, a, prev_b, b)", hint: "Bullish crossover check" },
  { label: "ta.cross_below(...)", insert: "ta.cross_below(prev_a, a, prev_b, b)", hint: "Bearish crossunder check" },
  { label: 'print("debug")', insert: 'print(f"Close={ctx[\'close\']}")', hint: "Log to sandbox console" },
];

const PY_KEYWORDS = new Set([
  "def", "return", "if", "elif", "else", "for", "in", "and", "or", "not",
  "while", "break", "continue", "pass", "lambda", "is", "None", "True", "False",
]);
const PY_BUILTINS = new Set(["print", "len", "sum", "abs", "min", "max", "round", "int", "float", "range", "ta", "ctx"]);

function highlightPythonLine(line: string): React.ReactNode {
  const commentIdx = line.indexOf("#");
  const codePart = commentIdx >= 0 ? line.slice(0, commentIdx) : line;
  const commentPart = commentIdx >= 0 ? line.slice(commentIdx) : "";

  const tokens = codePart.split(/(\s+|"[^"]*"|'[^']*'|\b[A-Za-z_]\w*\b|\b\d+(?:\.\d+)?\b|[()[\]{}:.,=<>+\-*/]+)/g);
  return (
    <>
      {tokens.map((tok, i) => {
        if (!tok) return null;
        if ((tok.startsWith('"') && tok.endsWith('"')) || (tok.startsWith("'") && tok.endsWith("'"))) {
          return <span key={i} className="text-amber-300">{tok}</span>;
        }
        if (PY_KEYWORDS.has(tok)) {
          return <span key={i} className="text-purple-400 font-semibold">{tok}</span>;
        }
        if (PY_BUILTINS.has(tok)) {
          return <span key={i} className="text-cyan-300">{tok}</span>;
        }
        if (/^\d+(?:\.\d+)?$/.test(tok)) {
          return <span key={i} className="text-emerald-300">{tok}</span>;
        }
        return <span key={i} className="text-[#e2e8f0]">{tok}</span>;
      })}
      {commentPart && <span className="text-[#64748b] italic">{commentPart}</span>}
    </>
  );
}

interface Props {
  code: string;
  onChangeCode: (next: string) => void;
  symbol: string;
  timeframe: string;
}

export default function CodeLabEditor({ code, onChangeCode, symbol, timeframe }: Props) {
  const [templates, setTemplates] = useState<any[]>([]);
  const [selectedTpl, setSelectedTpl] = useState<string>("");
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<any>(null);
  const [showAutocomplete, setShowAutocomplete] = useState(false);
  const [acFilter, setAcFilter] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const preRef = useRef<HTMLPreElement>(null);

  useEffect(() => {
    api.getCodeLabTemplates()
      .then((res) => setTemplates(res.templates || []))
      .catch(() => {});
  }, []);

  const lines = useMemo(() => (code || "").split("\n"), [code]);
  const errorLine = testResult && !testResult.ok ? Number(testResult.line || 0) : 0;

  const filteredAc = useMemo(() => {
    const q = acFilter.toLowerCase();
    return AUTOCOMPLETE_ITEMS.filter((it) => !q || it.label.toLowerCase().includes(q) || it.hint.toLowerCase().includes(q));
  }, [acFilter]);

  const handleRunTest = async () => {
    setTesting(true);
    try {
      const res = await api.testCodeLab({ code, symbol, timeframe, bars: 120 });
      setTestResult(res);
    } catch (err: any) {
      setTestResult({ valid: false, ok: false, error: err?.message || "Sandbox request failed", line: 1, logs: [], signals: [] });
    } finally {
      setTesting(false);
    }
  };

  const insertSnippet = (snippet: string) => {
    const el = textareaRef.current;
    if (!el) {
      onChangeCode(`${code}\n${snippet}`);
      setShowAutocomplete(false);
      return;
    }
    const start = el.selectionStart;
    const end = el.selectionEnd;
    const next = code.slice(0, start) + snippet + code.slice(end);
    onChangeCode(next);
    setShowAutocomplete(false);
    requestAnimationFrame(() => {
      el.focus();
      el.selectionStart = el.selectionEnd = start + snippet.length;
    });
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Tab") {
      e.preventDefault();
      insertSnippet("    ");
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.code === "Space") {
      e.preventDefault();
      setAcFilter("");
      setShowAutocomplete((v) => !v);
    }
  };

  const handleScrollSync = () => {
    if (textareaRef.current && preRef.current) {
      preRef.current.scrollTop = textareaRef.current.scrollTop;
      preRef.current.scrollLeft = textareaRef.current.scrollLeft;
    }
  };

  return (
    <div className="space-y-3 text-xs">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-lg bg-[#0d121b] border border-[#1e293b]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-white font-semibold">
            <FileCode2 className="w-4 h-4 text-terminal-accent" />
            Isolated Python Sandbox
          </span>
          <select
            value={selectedTpl}
            onChange={(e) => {
              const id = e.target.value;
              setSelectedTpl(id);
              const found = templates.find((t) => t.id === id);
              if (found) onChangeCode(found.code);
            }}
            className="px-2.5 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white"
          >
            <option value="">Load Strategy Template...</option>
            {templates.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} ({t.timeframe})
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => {
              setAcFilter("");
              setShowAutocomplete((v) => !v);
            }}
            className="px-2.5 py-1 rounded bg-[#141b29] border border-[#1e293b] text-[#cbd5e1] hover:text-white flex items-center gap-1"
          >
            <Sparkles className="w-3 h-3 text-cyan-400" />
            Snippets (Ctrl+Space)
          </button>
        </div>

        <button
          type="button"
          disabled={testing}
          onClick={handleRunTest}
          className="px-3.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold flex items-center gap-1.5"
        >
          <Play className="w-3.5 h-3.5" />
          {testing ? "Running Sandbox..." : `Test on ${symbol} (${timeframe})`}
        </button>
      </div>

      {/* Autocomplete / Snippet Bar */}
      {showAutocomplete && (
        <div className="p-2 rounded-lg bg-[#0d121b] border border-cyan-500/40 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <input
              type="text"
              value={acFilter}
              onChange={(e) => setAcFilter(e.target.value)}
              placeholder="Filter ctx / ta helpers..."
              className="px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white text-[11px] flex-1"
            />
            <button type="button" onClick={() => setShowAutocomplete(false)} className="text-[#8492a6] hover:text-white text-[11px]">
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-1 max-h-36 overflow-y-auto">
            {filteredAc.map((item) => (
              <button
                key={item.label}
                type="button"
                onClick={() => insertSnippet(item.insert)}
                className="text-left p-1.5 rounded bg-[#141b29] hover:bg-[#1e293b] border border-[#1e293b]"
              >
                <div className="font-mono text-cyan-300 text-[11px]">{item.label}</div>
                <div className="text-[10px] text-[#8492a6]">{item.hint}</div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Syntax-Highlighted Editor */}
      <div className="relative flex rounded-lg border border-[#1e293b] bg-[#080b11] overflow-hidden font-mono text-[12px] leading-5 h-[320px]">
        {/* Line Numbers */}
        <div className="w-10 shrink-0 py-2.5 bg-[#0d121b] border-r border-[#1e293b] text-right pr-2 select-none text-[#64748b] overflow-hidden">
          {lines.map((_, idx) => {
            const ln = idx + 1;
            return (
              <div key={ln} className={errorLine === ln ? "text-red-400 font-bold bg-red-500/15" : ""}>
                {ln}
              </div>
            );
          })}
        </div>

        {/* Highlighted Overlay + Transparent Textarea */}
        <div className="relative flex-1 overflow-hidden">
          <pre
            ref={preRef}
            aria-hidden="true"
            className="absolute inset-0 m-0 p-2.5 pointer-events-none overflow-hidden whitespace-pre font-mono text-[12px] leading-5"
          >
            {lines.map((line, idx) => (
              <div
                key={idx}
                className={errorLine === idx + 1 ? "bg-red-500/15" : ""}
              >
                {line ? highlightPythonLine(line) : " "}
              </div>
            ))}
          </pre>
          <textarea
            ref={textareaRef}
            value={code}
            onChange={(e) => onChangeCode(e.target.value)}
            onKeyDown={handleKeyDown}
            onScroll={handleScrollSync}
            spellCheck={false}
            autoCapitalize="off"
            autoComplete="off"
            autoCorrect="off"
            className="relative z-10 w-full h-full p-2.5 bg-transparent text-transparent caret-white resize-none focus:outline-none font-mono text-[12px] leading-5 whitespace-pre overflow-auto"
          />
        </div>
      </div>

      {/* Sandbox Execution Output, Logs & Debugging */}
      {testResult && (
        <div className="rounded-lg border border-[#1e293b] bg-[#0d121b] p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            {testResult.ok ? (
              <span className="inline-flex items-center gap-1.5 text-emerald-300 font-semibold">
                <CheckCircle2 className="w-4 h-4" />
                Sandbox Passed · {testResult.bars_evaluated} bars evaluated · {testResult.signals_count ?? 0} signal(s)
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 text-red-300 font-semibold">
                <AlertCircle className="w-4 h-4" />
                Line {testResult.line || 1}: {testResult.error}
              </span>
            )}
            <span className="font-mono text-[11px] text-[#8492a6]">{testResult.runtime_ms ?? 0} ms</span>
          </div>

          {/* Print / Debug Logs */}
          {testResult.logs && testResult.logs.length > 0 && (
            <div className="rounded bg-[#080b11] border border-[#1e293b] p-2 space-y-1 max-h-28 overflow-y-auto">
              <div className="text-[10px] uppercase text-[#8492a6] flex items-center gap-1 font-semibold">
                <Terminal className="w-3 h-3" /> Execution Logs ({testResult.logs.length})
              </div>
              {testResult.logs.map((l: string, i: number) => (
                <div key={i} className="font-mono text-[11px] text-cyan-200">{l}</div>
              ))}
            </div>
          )}

          {/* Recent Triggered Signals */}
          {testResult.signals && testResult.signals.length > 0 && (
            <div className="rounded bg-[#080b11] border border-[#1e293b] p-2 max-h-36 overflow-y-auto">
              <div className="text-[10px] uppercase text-[#8492a6] font-semibold mb-1">
                Sample Triggered Signals (Latest {testResult.signals.length})
              </div>
              <div className="space-y-1 font-mono text-[11px]">
                {testResult.signals.slice().reverse().slice(0, 8).map((s: any, idx: number) => (
                  <div key={idx} className="flex items-center justify-between gap-2 border-b border-[#141b29] pb-0.5">
                    <span className={s.signal === "BUY" ? "text-emerald-400 font-semibold" : "text-red-400 font-semibold"}>
                      {s.signal} @ {s.price}
                    </span>
                    <span className="text-[#8492a6] truncate">{s.reason}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
