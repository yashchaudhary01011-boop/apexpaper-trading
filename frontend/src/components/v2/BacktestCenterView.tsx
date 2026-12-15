"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  FlaskConical,
  Play,
  AlertCircle,
  Download,
  Shuffle,
  Grid,
  GitCompare,
  ShieldCheck,
  Activity,
} from "lucide-react";
import { api } from "@/lib/api";
import { Instrument } from "@/types/trading";
import { EmptyState, SectionHeader, StatTile, StatusBadge, SurfaceCard } from "@/components/ui/SurfaceCard";

type BtTab = "overview" | "trades" | "walkforward" | "montecarlo" | "regimes";

interface Props {
  instruments: Instrument[];
  isBeginner?: boolean;
}

export default function BacktestCenterView({ instruments, isBeginner = false }: Props) {
  const [tab, setTab] = useState<BtTab>("overview");
  const [strategies, setStrategies] = useState<any[]>([]);
  const [history, setHistory] = useState<any[]>([]);
  const [strategyId, setStrategyId] = useState("");
  const [symbol, setSymbol] = useState("BTC-USD");
  const [timeframe, setTimeframe] = useState("15m");
  const [lookbackDays, setLookbackDays] = useState("90");
  const [capital, setCapital] = useState("100000");
  const [riskPct, setRiskPct] = useState("1.0");
  const [leverage, setLeverage] = useState("1");
  const [spreadBps, setSpreadBps] = useState("2.0");
  const [commBps, setCommBps] = useState("5.0");
  const [slipBps, setSlipBps] = useState("1.5");
  const [dirOverride, setDirOverride] = useState<"" | "BOTH" | "LONG" | "SHORT">("");

  const [result, setResult] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [asyncMode, setAsyncMode] = useState(false);
  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Trade table filters
  const [tradeSearch, setTradeSearch] = useState("");
  const [tradeSide, setTradeSide] = useState<"ALL" | "LONG" | "SHORT">("ALL");
  const [tradeOutcome, setTradeOutcome] = useState<"ALL" | "WIN" | "LOSS">("ALL");

  // Monte Carlo & Sensitivity & Comparison state
  const [mcSims, setMcSims] = useState("500");
  const [mcSeed, setMcSeed] = useState("42");
  const [mcRuin, setMcRuin] = useState("25");
  const [mcResult, setMcResult] = useState<any>(null);
  const [sensResult, setSensResult] = useState<any>(null);
  const [sensLoading, setSensLoading] = useState(false);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareResult, setCompareResult] = useState<any>(null);

  const loadData = useCallback(async () => {
    try {
      const [strats, runs] = await Promise.all([api.getStrategies(), api.getBacktests()]);
      setStrategies(strats || []);
      setHistory(runs || []);
      if (!strategyId && strats?.length > 0) setStrategyId(strats[0].id);
      if (!result && runs?.length > 0) {
        setResult(runs[0]);
        setMcResult(runs[0]?.analytics?.monte_carlo || null);
        setSensResult(runs[0]?.analytics?.sensitivity || null);
      }
    } catch {
      // ignore transient errors
    }
  }, [strategyId, result]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    if (!activeJobId) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const detail = await api.getBacktestDetail(activeJobId);
        if (cancelled) return;
        setResult(detail);
        if (detail?.status === "COMPLETED" || detail?.status === "FAILED" || detail?.status === "CANCELLED") {
          setActiveJobId(null);
          setRunning(false);
          setMcResult(detail?.analytics?.monte_carlo || null);
          setSensResult(detail?.analytics?.sensitivity || null);
          if (detail?.status === "FAILED" && detail?.error_message) {
            setError(detail.error_message);
          }
          loadData();
        }
      } catch (err: any) {
        if (!cancelled) {
          setError(err?.message || "Failed to poll backtest status");
          setActiveJobId(null);
          setRunning(false);
        }
      }
    };
    const timer = setInterval(poll, 1200);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeJobId, loadData]);

  const handleRun = async () => {
    if (!strategyId) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.runBacktest({
        strategy_id: strategyId,
        symbols: [symbol],
        timeframe,
        lookback_days: Number(lookbackDays) || 90,
        initial_capital: Number(capital) || 100000,
        risk_per_trade_pct: Number(riskPct) || 1.0,
        leverage: Number(leverage) || 1.0,
        spread_bps: Number(spreadBps) || 2.0,
        commission_bps: Number(commBps) || 5.0,
        slippage_bps: Number(slipBps) || 1.5,
        async_mode: asyncMode,
        ...(dirOverride ? { direction_override: dirOverride } : {}),
      });
      setResult(res);
      if (res?.status === "QUEUED" || res?.status === "RUNNING") {
        setActiveJobId(res.id);
        return;
      }
      setMcResult(res?.analytics?.monte_carlo || null);
      setSensResult(res?.analytics?.sensitivity || null);
      loadData();
      setRunning(false);
    } catch (err: any) {
      setError(err?.message || "Backtest failed");
      setRunning(false);
    }
  };

  const handleCancel = async () => {
    const targetId = activeJobId || result?.id;
    if (!targetId) return;
    try {
      const res = await api.cancelBacktest(targetId);
      setResult((prev: any) => (prev ? { ...prev, status: res?.status || "CANCELLED" } : prev));
      setActiveJobId(null);
      setRunning(false);
      loadData();
    } catch (err: any) {
      setError(err?.message || "Failed to cancel backtest");
    }
  };

  const handleExportCsv = async () => {
    if (!result?.id) return;
    const csvText = await api.downloadBacktestCsv(result.id);
    const blob = new Blob([csvText], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `apexpaper_backtest_${result.id.slice(0, 8)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleRunMc = async () => {
    if (!result?.id) return;
    setError(null);
    try {
      const mc = await api.runBacktestMonteCarlo(result.id, {
        simulations: Number(mcSims) || 500,
        seed: Number(mcSeed) || 42,
        ruin_drawdown_pct: Number(mcRuin) || 25,
        method: "bootstrap",
      });
      setMcResult(mc);
    } catch (err: any) {
      setError(err?.message || "Monte Carlo failed");
    }
  };

  const handleRunSens = async () => {
    if (!result?.id) return;
    setSensLoading(true);
    setError(null);
    try {
      const sens = await api.runBacktestSensitivity(result.id, {
        symbol,
        sl_values: [1.0, 1.5, 2.0, 2.5],
        tp_values: [2.0, 3.0, 4.0, 5.0],
      });
      setSensResult(sens);
    } catch (err: any) {
      setError(err?.message || "Sensitivity analysis failed");
    } finally {
      setSensLoading(false);
    }
  };

  const handleCompare = async () => {
    if (compareIds.length < 2) return;
    const cmp = await api.compareBacktests(compareIds);
    setCompareResult(cmp);
  };

  const metrics = result?.metrics || {};
  const robustness = result?.robustness || {};
  const trades: any[] = result?.trades || [];
  const curve: any[] = result?.equity_curve || [];
  const ddCurve: any[] = result?.analytics?.extended?.drawdown_curve || [];
  const regimes: any[] = result?.analytics?.regimes?.regimes || [];
  const wfWindows: any[] = metrics.walk_forward || [];
  const monthly: any[] = metrics.monthly_returns || [];

  const filteredTrades = useMemo(() => {
    return trades.filter((t) => {
      if (tradeSide !== "ALL" && t.side !== tradeSide) return false;
      if (tradeOutcome === "WIN" && t.net_pnl <= 0) return false;
      if (tradeOutcome === "LOSS" && t.net_pnl > 0) return false;
      if (tradeSearch.trim()) {
        const q = tradeSearch.toLowerCase();
        return (
          String(t.symbol || "").toLowerCase().includes(q) ||
          String(t.close_reason || "").toLowerCase().includes(q) ||
          String(t.reason || "").toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [trades, tradeSide, tradeOutcome, tradeSearch]);

  const minEq = curve.length ? Math.min(...curve.map((p) => p.equity ?? p.value ?? 0)) : 0;
  const maxEq = curve.length ? Math.max(...curve.map((p) => p.equity ?? p.value ?? 0)) : 1;
  const span = Math.max(maxEq - minEq, 1);
  const svgPts = curve
    .map((p, idx) => `${curve.length > 1 ? (idx / (curve.length - 1)) * 600 : 300},${135 - (((p.equity ?? 0) - minEq) / span) * 115}`)
    .join(" ");

  const maxDdPlot = ddCurve.length ? Math.max(...ddCurve.map((d) => d.drawdown_pct || 0), 1) : 1;
  const ddPts = ddCurve
    .map((d, idx) => `${ddCurve.length > 1 ? (idx / (ddCurve.length - 1)) * 600 : 300},${15 + ((d.drawdown_pct || 0) / maxDdPlot) * 110}`)
    .join(" ");

  return (
    <div className="p-4 h-full overflow-y-auto space-y-4">
      <SurfaceCard>
        <SectionHeader
          title={isBeginner ? "Backtesting — Test My Strategy on Past Data" : "Backtest Center — Quantitative Research & Validation"}
          subtitle={
            isBeginner
              ? "See how your strategy performed on real past market prices. Note: Past results do not guarantee future profits."
              : "Real historical candles, causal HTF/walk-forward, Monte Carlo, sensitivity & market regimes"
          }
          right={
            <div className="flex flex-wrap items-center gap-2">
              {history.length > 0 && (
                <select
                  value={result?.id || ""}
                  onChange={(e) => {
                    const found = history.find((h) => h.id === e.target.value);
                    if (found) {
                      setResult(found);
                      setMcResult(found?.analytics?.monte_carlo || null);
                      setSensResult(found?.analytics?.sensitivity || null);
                    }
                  }}
                  className="px-2.5 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-xs text-white max-w-[180px]"
                >
                  {history.map((h) => (
                    <option key={h.id} value={h.id}>
                      {(h.symbols || []).join(",")} · {h.timeframe} (v{h.strategy_version})
                    </option>
                  ))}
                </select>
              )}
              <label className="flex items-center gap-1.5 text-xs text-[#8492a6] px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] cursor-pointer">
                <input
                  type="checkbox"
                  checked={asyncMode}
                  onChange={(e) => setAsyncMode(e.target.checked)}
                  className="accent-terminal-accent"
                />
                Async Job
              </label>
              <button
                type="button"
                disabled={running || !strategyId}
                onClick={handleRun}
                className="px-4 py-1.5 rounded-lg bg-terminal-accent hover:bg-blue-600 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" />
                {running ? (activeJobId ? "Testing..." : "Testing...") : isBeginner ? "Test My Strategy" : "Run Backtest"}
              </button>
              {(running || result?.status === "QUEUED" || result?.status === "RUNNING") && (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="px-3 py-1.5 rounded-lg bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-300 text-xs font-semibold"
                >
                  Cancel
                </button>
              )}
            </div>
          }
        />

        {/* Config Grid */}
        <div className="grid grid-cols-2 sm:grid-cols-5 lg:grid-cols-10 gap-2 mt-4 text-xs">
          <div className="col-span-2">
            <label className="block text-[#8492a6] mb-1">Strategy</label>
            <select value={strategyId} onChange={(e) => setStrategyId(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white">
              {strategies.length === 0 && <option value="">No saved strategies</option>}
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>{s.name} (v{s.version})</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Symbol</label>
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white">
              {(instruments.length ? instruments : [{ symbol: "BTC-USD" }, { symbol: "ETH-USD" }, { symbol: "NIFTY50" }]).map((i) => (
                <option key={i.symbol} value={i.symbol}>{i.symbol}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Timeframe</label>
            <select value={timeframe} onChange={(e) => setTimeframe(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white">
              {["1m", "5m", "15m", "1h", "4h", "1d"].map((tf) => (
                <option key={tf} value={tf}>{tf}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Days</label>
            <input type="number" value={lookbackDays} onChange={(e) => setLookbackDays(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Capital ($)</label>
            <input type="number" value={capital} onChange={(e) => setCapital(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Risk %</label>
            <input type="number" step="0.1" value={riskPct} onChange={(e) => setRiskPct(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Spread bps</label>
            <input type="number" step="0.1" value={spreadBps} onChange={(e) => setSpreadBps(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Fee bps</label>
            <input type="number" step="0.1" value={commBps} onChange={(e) => setCommBps(e.target.value)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white font-mono" />
          </div>
          <div>
            <label className="block text-[#8492a6] mb-1">Direction</label>
            <select value={dirOverride} onChange={(e) => setDirOverride(e.target.value as any)} className="w-full px-2 py-1.5 rounded-lg bg-[#080b11] border border-[#1e293b] text-white">
              <option value="">Strategy Default</option>
              <option value="BOTH">BOTH</option>
              <option value="LONG">LONG Only</option>
              <option value="SHORT">SHORT Only</option>
            </select>
          </div>
        </div>

        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#8492a6]">
          <span>
            Execution Policy: Historical backtester simulates <strong className="text-white">MARKET entries on next-bar open</strong> (LIMIT/STOP/STOP_LIMIT entries unsupported in historical OHLC; supported in live ExecutionEngine).
          </span>
          {result?.status && (
            <span className="font-mono px-2 py-0.5 rounded bg-[#080b11] border border-[#1e293b] text-white">
              Status: {result.status}
            </span>
          )}
        </div>

        {error && (
          <div className="mt-3 p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            {error}
          </div>
        )}
      </SurfaceCard>

      {!result ? (
        <EmptyState
          icon={<FlaskConical className="w-8 h-8" />}
          title="No Backtest Selected"
          description="Select a saved strategy and click Run Backtest to compute equity, walk-forward, Monte Carlo, sensitivity, and regime analytics."
        />
      ) : (
        <>
          {/* Sub-Navigation */}
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                { id: "overview", label: "Overview & Charts", icon: Activity },
                { id: "trades", label: `Trades (${trades.length})`, icon: Download },
                { id: "walkforward", label: "Walk-Forward & Robustness", icon: ShieldCheck },
                { id: "montecarlo", label: "Monte Carlo & Sensitivity", icon: Shuffle },
                { id: "regimes", label: "Regimes & Compare", icon: GitCompare },
              ] as { id: BtTab; label: string; icon: any }[]
            ).map((t) => {
              const Icon = t.icon;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 border transition ${
                    tab === t.id
                      ? "bg-terminal-accent/20 text-white border-terminal-accent"
                      : "bg-[#0f141e] text-[#8492a6] border-[#1e293b] hover:text-white"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span>{t.label}</span>
                </button>
              );
            })}
          </div>

          {tab === "overview" && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
                <StatTile label="Trades" value={String(metrics.total_trades ?? trades.length ?? 0)} />
                <StatTile label="Win Rate" value={`${Number(metrics.win_rate ?? 0).toFixed(1)}%`} tone={(metrics.win_rate ?? 0) >= 50 ? "bull" : "warn"} />
                <StatTile label="Net P&L" value={`${(metrics.net_pnl ?? 0) >= 0 ? "+" : ""}$${Number(metrics.net_pnl ?? 0).toFixed(2)}`} tone={(metrics.net_pnl ?? 0) >= 0 ? "bull" : "bear"} />
                <StatTile label="Profit Factor" value={Number(metrics.profit_factor ?? 0).toFixed(2)} />
                <StatTile label="Max DD" value={`${Number(metrics.max_drawdown_pct ?? 0).toFixed(2)}%`} tone="bear" />
                <StatTile label="Sharpe" value={metrics.sharpe_ratio !== null && metrics.sharpe_ratio !== undefined ? String(metrics.sharpe_ratio) : "—"} />
                <StatTile label="Sortino" value={metrics.sortino_ratio !== null && metrics.sortino_ratio !== undefined ? String(metrics.sortino_ratio) : "—"} />
                <StatTile label="Robustness" value={robustness.score !== undefined ? `${robustness.score}/100 (${robustness.grade})` : "—"} tone="accent" />
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <SurfaceCard>
                  <SectionHeader
                    title="Equity Curve"
                    subtitle={`Source: ${result.data_source || result.data_coverage?.data_source || "Historical"} · ${result.actual_days_covered ?? result.data_coverage?.actual_days_covered ?? "—"} days`}
                    badge={<StatusBadge label="Verified Bars" tone="bull" />}
                  />
                  <div className="w-full h-44 bg-[#080b11] rounded-lg border border-[#1e293b] p-2 mt-3">
                    <svg viewBox="0 0 600 150" className="w-full h-full" preserveAspectRatio="none">
                      <polyline fill="none" stroke="#3B82F6" strokeWidth="2" points={svgPts || "0,75 600,75"} />
                    </svg>
                  </div>
                </SurfaceCard>
                <SurfaceCard>
                  <SectionHeader title="Drawdown Curve (%)" subtitle={`Recovery Factor: ${metrics.recovery_factor ?? "—"} · Risk of Ruin: ${metrics.risk_of_ruin_pct !== null && metrics.risk_of_ruin_pct !== undefined ? `${metrics.risk_of_ruin_pct}%` : "N/A (<30 trades)"}`} />
                  <div className="w-full h-44 bg-[#080b11] rounded-lg border border-[#1e293b] p-2 mt-3">
                    <svg viewBox="0 0 600 150" className="w-full h-full" preserveAspectRatio="none">
                      <polyline fill="none" stroke="#EF4444" strokeWidth="2" points={ddPts || "0,15 600,15"} />
                    </svg>
                  </div>
                </SurfaceCard>
              </div>

              {monthly.length > 0 && (
                <SurfaceCard>
                  <SectionHeader title="Monthly Returns Breakdown" />
                  <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 mt-3 text-xs font-mono">
                    {monthly.map((m) => (
                      <div key={m.month} className="p-2 rounded bg-[#141b29] border border-[#1e293b] flex justify-between">
                        <span className="text-[#8492a6]">{m.month}</span>
                        <span className={m.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                          {m.net_pnl >= 0 ? "+" : ""}${m.net_pnl}
                        </span>
                      </div>
                    ))}
                  </div>
                </SurfaceCard>
              )}
            </>
          )}

          {tab === "trades" && (
            <SurfaceCard className="space-y-3">
              <SectionHeader
                title="Trade-by-Trade Analytics"
                right={
                  <div className="flex flex-wrap gap-2 text-xs">
                    <input value={tradeSearch} onChange={(e) => setTradeSearch(e.target.value)} placeholder="Search symbol/reason..." className="px-2.5 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white" />
                    <select value={tradeSide} onChange={(e) => setTradeSide(e.target.value as any)} className="px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white">
                      <option value="ALL">All Sides</option>
                      <option value="LONG">LONG</option>
                      <option value="SHORT">SHORT</option>
                    </select>
                    <select value={tradeOutcome} onChange={(e) => setTradeOutcome(e.target.value as any)} className="px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white">
                      <option value="ALL">All Outcomes</option>
                      <option value="WIN">Winners</option>
                      <option value="LOSS">Losers</option>
                    </select>
                    <button type="button" onClick={handleExportCsv} className="px-3 py-1 rounded bg-terminal-accent text-white font-semibold flex items-center gap-1">
                      <Download className="w-3.5 h-3.5" /> Export CSV
                    </button>
                  </div>
                }
              />
              <div className="overflow-x-auto max-h-[420px]">
                <table className="w-full text-xs text-left">
                  <thead className="text-[#8492a6] border-b border-[#1e293b]">
                    <tr>
                      <th className="py-2">Symbol</th>
                      <th>Side</th>
                      <th>Qty</th>
                      <th>Entry</th>
                      <th>Exit</th>
                      <th>Net P&amp;L</th>
                      <th>R</th>
                      <th>Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1e293b] font-mono">
                    {filteredTrades.map((t, i) => (
                      <tr key={i}>
                        <td className="py-1.5 text-white">{t.symbol}</td>
                        <td className={t.side === "LONG" ? "text-terminal-bull" : "text-terminal-bear"}>{t.side}</td>
                        <td>{t.qty}</td>
                        <td>{t.entry_price}</td>
                        <td>{t.exit_price}</td>
                        <td className={t.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                          {t.net_pnl >= 0 ? "+" : ""}${t.net_pnl}
                        </td>
                        <td>{t.r_multiple}R</td>
                        <td className="font-sans text-[#8492a6]">{t.close_reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </SurfaceCard>
          )}

          {tab === "walkforward" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <SurfaceCard className="space-y-3">
                <SectionHeader title="Walk-Forward Folds (Causal In-Sample → OOS)" />
                {wfWindows.length === 0 ? (
                  <div className="text-xs text-[#8492a6] py-4">Insufficient bars for 3-fold walk-forward split.</div>
                ) : (
                  <table className="w-full text-xs text-left font-mono">
                    <thead className="text-[#8492a6] border-b border-[#1e293b]">
                      <tr><th className="py-1.5">Fold</th><th>SL/TP</th><th>IS Return</th><th>OOS Return</th><th>OOS Trades</th></tr>
                    </thead>
                    <tbody className="divide-y divide-[#1e293b]">
                      {wfWindows.map((w, idx) => (
                        <tr key={idx}>
                          <td className="py-1.5">#{w.fold}</td>
                          <td>{w.selected_sl}% / {w.selected_tp}%</td>
                          <td className={w.in_sample_return_pct >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>{w.in_sample_return_pct}%</td>
                          <td className={w.out_of_sample_return_pct >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>{w.out_of_sample_return_pct}%</td>
                          <td>{w.oos_trades}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </SurfaceCard>

              <SurfaceCard className="space-y-2.5 text-xs">
                <SectionHeader title={`Robustness Diagnostics (${robustness.score ?? 0}/100 · Grade ${robustness.grade ?? "—"})`} />
                {robustness.warnings?.map((w: string, i: number) => (
                  <div key={i} className="p-2 rounded bg-amber-500/10 border border-amber-500/30 text-amber-300">⚠ {w}</div>
                ))}
                {robustness.strengths?.map((s: string, i: number) => (
                  <div key={i} className="text-emerald-300">✓ {s}</div>
                ))}
                {robustness.weaknesses?.map((wk: string, i: number) => (
                  <div key={i} className="text-red-300">✗ {wk}</div>
                ))}
              </SurfaceCard>
            </div>
          )}

          {tab === "montecarlo" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <SurfaceCard className="space-y-3 text-xs">
                <SectionHeader
                  title="Monte Carlo Simulation"
                  right={
                    <button type="button" onClick={handleRunMc} className="px-3 py-1 rounded bg-terminal-accent text-white font-semibold">
                      Run Monte Carlo
                    </button>
                  }
                />
                <div className="grid grid-cols-3 gap-2">
                  <div><label className="text-[#8492a6]">Simulations</label><input type="number" value={mcSims} onChange={(e) => setMcSims(e.target.value)} className="w-full px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono" /></div>
                  <div><label className="text-[#8492a6]">Seed</label><input type="number" value={mcSeed} onChange={(e) => setMcSeed(e.target.value)} className="w-full px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono" /></div>
                  <div><label className="text-[#8492a6]">Ruin DD %</label><input type="number" value={mcRuin} onChange={(e) => setMcRuin(e.target.value)} className="w-full px-2 py-1 rounded bg-[#080b11] border border-[#1e293b] text-white font-mono" /></div>
                </div>
                {mcResult && !mcResult.error ? (
                  <div className="grid grid-cols-2 gap-2 font-mono">
                    <div className="p-2 rounded bg-[#141b29]">P5 Equity: ${mcResult.equity_percentiles?.p5}</div>
                    <div className="p-2 rounded bg-[#141b29]">P50 Equity: ${mcResult.equity_percentiles?.p50}</div>
                    <div className="p-2 rounded bg-[#141b29]">P95 Equity: ${mcResult.equity_percentiles?.p95}</div>
                    <div className="p-2 rounded bg-[#141b29]">P95 Max DD: {mcResult.drawdown_percentiles?.p95}%</div>
                    <div className="p-2 rounded bg-[#141b29]">Prob. Loss: {mcResult.probability_of_loss_pct}%</div>
                    <div className="p-2 rounded bg-[#141b29]">Prob. Breach: {mcResult.probability_of_breach_pct}%</div>
                  </div>
                ) : (
                  <div className="text-[#8492a6]">{mcResult?.error || "Click Run Monte Carlo to simulate equity paths."}</div>
                )}
              </SurfaceCard>

              <SurfaceCard className="space-y-3 text-xs">
                <SectionHeader
                  title="Parameter Sensitivity (SL × TP Grid)"
                  right={
                    <button type="button" disabled={sensLoading} onClick={handleRunSens} className="px-3 py-1 rounded bg-terminal-accent disabled:opacity-50 text-white font-semibold flex items-center gap-1">
                      <Grid className="w-3.5 h-3.5" /> {sensLoading ? "Running..." : "Run Grid"}
                    </button>
                  }
                />
                {sensResult?.cells?.length ? (
                  <div className="grid grid-cols-4 gap-1.5 font-mono text-[11px]">
                    {sensResult.cells.map((c: any, idx: number) => (
                      <div key={idx} className={`p-2 rounded border ${c.oos_return_pct > 0 ? "bg-emerald-500/10 border-emerald-500/30" : "bg-[#141b29] border-[#1e293b]"}`}>
                        <div className="text-[#8492a6]">SL {c.sl_pct} / TP {c.tp_pct}</div>
                        <div className="text-white">IS: {c.in_sample_return_pct}%</div>
                        <div className={c.oos_return_pct >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>OOS: {c.oos_return_pct}%</div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-[#8492a6]">{sensResult?.error || "Click Run Grid to evaluate SL/TP parameter stability across in-sample and OOS windows."}</div>
                )}
              </SurfaceCard>
            </div>
          )}

          {tab === "regimes" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <SurfaceCard className="space-y-3 text-xs">
                <SectionHeader title="Market Regime Breakdown" />
                {regimes.length === 0 ? (
                  <div className="text-[#8492a6]">No trades mapped to market regimes yet.</div>
                ) : (
                  <table className="w-full text-left font-mono">
                    <thead className="text-[#8492a6] border-b border-[#1e293b]">
                      <tr><th className="py-1.5">Regime</th><th>Trades</th><th>Win %</th><th>PF</th><th>Net P&amp;L</th></tr>
                    </thead>
                    <tbody className="divide-y divide-[#1e293b]">
                      {regimes.map((r) => (
                        <tr key={r.regime}>
                          <td className="py-1.5 font-sans text-white">{r.regime}</td>
                          <td>{r.trades}</td>
                          <td>{r.win_rate}%</td>
                          <td>{r.profit_factor}</td>
                          <td className={r.net_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>${r.net_pnl}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </SurfaceCard>

              <SurfaceCard className="space-y-3 text-xs">
                <SectionHeader
                  title="Compare Backtest Runs"
                  right={
                    <button type="button" disabled={compareIds.length < 2} onClick={handleCompare} className="px-3 py-1 rounded bg-terminal-accent disabled:opacity-50 text-white font-semibold">
                      Compare ({compareIds.length})
                    </button>
                  }
                />
                <div className="space-y-1 max-h-32 overflow-y-auto">
                  {history.filter((h) => h.status === "COMPLETED").slice(0, 8).map((h) => (
                    <label key={h.id} className="flex items-center gap-2 text-[#cbd5e1]">
                      <input
                        type="checkbox"
                        checked={compareIds.includes(h.id)}
                        onChange={(e) =>
                          setCompareIds((prev) =>
                            e.target.checked ? [...prev, h.id] : prev.filter((x) => x !== h.id)
                          )
                        }
                      />
                      <span>{(h.symbols || []).join(",")} · {h.timeframe} (v{h.strategy_version}) — Net ${h.metrics?.net_pnl}</span>
                    </label>
                  ))}
                </div>
                {compareResult && (
                  <div className="space-y-1.5 pt-2 border-t border-[#1e293b]">
                    {compareResult.assumption_warnings?.map((w: string, i: number) => (
                      <div key={i} className="text-amber-300">⚠ {w}</div>
                    ))}
                    <div className="grid grid-cols-2 gap-2 font-mono">
                      {compareResult.runs?.map((r: any) => (
                        <div key={r.id} className="p-2 rounded bg-[#141b29] border border-[#1e293b]">
                          <div className="text-white">{(r.symbols || []).join(",")} v{r.strategy_version}</div>
                          <div>Net: ${r.metrics?.net_pnl} · PF: {r.metrics?.profit_factor}</div>
                          <div>DD: {r.metrics?.max_drawdown_pct}% · Sharpe: {r.metrics?.sharpe_ratio ?? "—"}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </SurfaceCard>
            </div>
          )}
        </>
      )}
    </div>
  );
}
