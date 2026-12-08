"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import {
  Instrument,
  MarketTick,
  Order,
  Position,
  SimulatorConfig,
  Trade,
  TradingAccount,
} from "@/types/trading";

export function useAccountState(
  instruments: Instrument[],
  ticks: Record<string, MarketTick>
) {
  const [accounts, setAccounts] = useState<TradingAccount[]>([]);
  const [activeAccountId, setActiveAccountId] = useState<string>("");
  const [positions, setPositions] = useState<Position[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [simConfig, setSimConfig] = useState<SimulatorConfig | null>(null);

  const activeAccountIdRef = useRef<string>("");
  activeAccountIdRef.current = activeAccountId;

  const refreshAccountData = useCallback(async (accId: string) => {
    if (!accId) return;
    try {
      const [accs, pos, ord, trd] = await Promise.all([
        api.getAccounts(),
        api.getPositions(accId),
        api.getOrders(accId),
        api.getTrades(accId),
      ]);
      setAccounts(accs);
      setPositions(pos);
      setOrders(ord);
      setTrades(trd);
    } catch {
      // ignore transient errors
    }
  }, []);

  const activeAccount = useMemo(
    () => accounts.find((a) => a.id === activeAccountId) || accounts[0] || null,
    [accounts, activeAccountId]
  );

  const fxRateToUsd = useCallback(
    (symbol: string) => {
      const inst = instruments.find((i) => i.symbol === symbol);
      const qc = inst?.quote_asset || "USD";
      if (qc === "USD") return 1;
      if (qc === "INR") {
        const rate = ticks["USD-INR"]?.price || 84.55;
        return 1 / rate;
      }
      if (qc === "JPY") {
        const rate = ticks["USD-JPY"]?.price || 150.4;
        return 1 / rate;
      }
      return 1;
    },
    [instruments, ticks]
  );

  const livePositions = useMemo(() => {
    return positions.map((p) => {
      const t = ticks[p.symbol];
      if (!t) return p;
      const mark = t.price;
      const fx = fxRateToUsd(p.symbol);
      const upnl =
        (p.side === "LONG"
          ? (mark - p.avg_entry_price) * p.quantity
          : (p.avg_entry_price - mark) * p.quantity) * fx;
      const upnlPct = p.margin_used > 0 ? (upnl / p.margin_used) * 100 : 0;
      return {
        ...p,
        mark_price: mark,
        unrealized_pnl: upnl,
        unrealized_pnl_pct: upnlPct,
      };
    });
  }, [positions, ticks, fxRateToUsd]);

  const liveAccount = useMemo(() => {
    if (!activeAccount) return null;
    const upnl = livePositions.reduce((s, p) => s + p.unrealized_pnl, 0);
    const marginUsed = livePositions.reduce((s, p) => s + p.margin_used, 0);
    const equity = activeAccount.balance + upnl;
    const buyingPower = Math.max(0, (equity - marginUsed) * activeAccount.default_leverage);
    const peakEquity = Math.max(activeAccount.peak_equity, equity);
    const drawdownPct = peakEquity > 0 ? Math.max(0, ((peakEquity - equity) / peakEquity) * 100) : 0;
    const dailyStart = activeAccount.daily_start_equity || activeAccount.initial_balance;
    const dailyPnl = equity - dailyStart;
    const dailyPnlPct = dailyStart > 0 ? (dailyPnl / dailyStart) * 100 : 0;
    return {
      ...activeAccount,
      equity,
      unrealized_pnl: upnl,
      margin_used: marginUsed,
      buying_power: buyingPower,
      peak_equity: peakEquity,
      drawdown_pct: drawdownPct,
      daily_pnl: dailyPnl,
      daily_pnl_pct: dailyPnlPct,
    };
  }, [activeAccount, livePositions]);

  return {
    accounts,
    setAccounts,
    activeAccountId,
    setActiveAccountId,
    activeAccountIdRef,
    activeAccount,
    positions,
    orders,
    trades,
    simConfig,
    setSimConfig,
    livePositions,
    liveAccount,
    refreshAccountData,
  };
}
