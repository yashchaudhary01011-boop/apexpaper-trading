"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  CandlestickChart as ChartIcon,
  LogOut,
  Settings,
  Wallet,
  Wifi,
  WifiOff,
  AlertTriangle,
} from "lucide-react";
import { api, getToken, setToken, WS_URL } from "@/lib/api";
import {
  Instrument,
  MarketHealth,
  MarketTick,
  Order,
  Position,
  SimulatorConfig,
  Trade,
  TradingAccount,
  User,
} from "@/types/trading";
import AuthScreen from "@/components/AuthScreen";
import Watchlist from "@/components/Watchlist";
import CandlestickChart from "@/components/CandlestickChart";
import OrderPanel from "@/components/OrderPanel";
import PositionsOrdersPanel from "@/components/PositionsOrdersPanel";
import AnalyticsView from "@/components/AnalyticsView";
import JournalView from "@/components/JournalView";
import PortfolioView from "@/components/PortfolioView";
import SettingsView from "@/components/SettingsView";
import ApexPilotView from "@/components/ApexPilotView";

type NavTab = "terminal" | "apexpilot" | "portfolio" | "analytics" | "journal" | "settings";

export default function TradingApp() {
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [nav, setNav] = useState<NavTab>("terminal");
  const [instruments, setInstruments] = useState<Instrument[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState<string>("BTC-USD");
  const [ticks, setTicks] = useState<Record<string, MarketTick>>({});
  const [health, setHealth] = useState<MarketHealth | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const [accounts, setAccounts] = useState<TradingAccount[]>([]);
  const [activeAccountId, setActiveAccountId] = useState<string>("");
  const [positions, setPositions] = useState<Position[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [trades, setTrades] = useState<Trade[]>([]);
  const [simConfig, setSimConfig] = useState<SimulatorConfig | null>(null);
  const [botSignals, setBotSignals] = useState<any[]>([]);
  const [notifications, setNotifications] = useState<any[]>([]);
  const [showNotifs, setShowNotifs] = useState(false);
  const [toast, setToast] = useState<{ title: string; message: string } | null>(null);

  const wsRef = useRef<WebSocket | null>(null);
  const activeAccountIdRef = useRef<string>("");
  activeAccountIdRef.current = activeAccountId;

  // Check existing JWT on mount
  useEffect(() => {
    const token = getToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => setToken(null))
      .finally(() => setAuthChecked(true));
  }, []);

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

  // Load initial data after login
  useEffect(() => {
    if (!user) return;
    Promise.all([
      api.getInstruments(),
      api.getAccounts(),
      api.getConfig(),
      api.getMarketHealth(),
      api.getBotSignals().catch(() => []),
      api.getBotNotifications().catch(() => []),
    ])
      .then(([insts, accs, cfg, h, sigs, notifs]) => {
        setInstruments(insts);
        const initTicks: Record<string, MarketTick> = {};
        for (const i of insts) {
          if (i.tick) initTicks[i.symbol] = i.tick;
        }
        setTicks(initTicks);
        setSimConfig(cfg);
        setHealth(h);
        setAccounts(accs);
        setBotSignals(sigs);
        setNotifications(notifs);
        if (accs.length > 0) {
          setActiveAccountId(accs[0].id);
        }
      })
      .catch(() => {});
  }, [user]);

  useEffect(() => {
    if (user && activeAccountId) {
      refreshAccountData(activeAccountId);
    }
  }, [user, activeAccountId, refreshAccountData]);

  // WebSocket live stream with auto-reconnect
  useEffect(() => {
    if (!user) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    let pingTimer: ReturnType<typeof setInterval>;

    const connect = () => {
      if (!alive) return;
      const token = getToken();
      const wsEndpoint = token ? `${WS_URL}?token=${encodeURIComponent(token)}` : WS_URL;
      const ws = new WebSocket(wsEndpoint);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) ws.send("ping");
        }, 5000);
      };

      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data);
          if (msg.type === "snapshot") {
            setHealth(msg.data.health);
            setTicks((prev) => ({ ...prev, ...msg.data.ticks }));
          } else if (msg.type === "tick") {
            const t: MarketTick = msg.data;
            setTicks((prev) => ({ ...prev, [t.symbol]: t }));
            setHealth((prev) =>
              prev
                ? {
                    ...prev,
                    connected: true,
                    provider_name: t.provider,
                    is_live_market_data: t.is_live,
                    last_tick_ms: t.timestamp_ms,
                  }
                : prev
            );
          } else if (msg.type === "pong") {
            setHealth(msg.data.health);
          } else if (msg.type === "account_update") {
            const targetId = activeAccountIdRef.current;
            if (targetId && msg.data.account_id === targetId) {
              refreshAccountData(targetId);
            }
          } else if (msg.type === "bot_signal") {
            setBotSignals((prev) => [msg.data, ...prev].slice(0, 100));
          } else if (msg.type === "bot_notification") {
            setNotifications((prev) =>
              prev.some((n) => n.id === msg.data.id) ? prev : [msg.data, ...prev].slice(0, 50)
            );
            setToast({ title: msg.data.title, message: msg.data.message });
            setTimeout(() => setToast(null), 5000);
          }
        } catch {
          // ignore
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        clearInterval(pingTimer);
        if (alive) {
          timer = setTimeout(connect, 2000);
        }
      };
    };

    connect();
    return () => {
      alive = false;
      clearTimeout(timer);
      clearInterval(pingTimer);
      wsRef.current?.close();
    };
  }, [user, refreshAccountData]);

  const activeAccount = useMemo(
    () => accounts.find((a) => a.id === activeAccountId) || accounts[0] || null,
    [accounts, activeAccountId]
  );

  const selectedInstrument = useMemo(
    () => instruments.find((i) => i.symbol === selectedSymbol) || instruments[0] || null,
    [instruments, selectedSymbol]
  );

  // Live Unrealized P&L calculation on the client from live ticks (with FX normalization)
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

  const liveEquity = liveAccount?.equity ?? 0;

  const activePositionForChart = useMemo(
    () => livePositions.find((p) => p.symbol === selectedSymbol) || null,
    [livePositions, selectedSymbol]
  );

  if (!authChecked) {
    return (
      <div className="min-h-screen bg-terminal-bg flex items-center justify-center text-xs text-terminal-muted">
        Initializing ApexPaper Terminal...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(u) => setUser(u)} />;
  }

  const lastUpdateStr = health?.last_tick_ms
    ? new Date(health.last_tick_ms).toLocaleTimeString()
    : "—";

  return (
    <div className="min-h-screen lg:h-screen flex flex-col bg-terminal-bg text-terminal-text lg:overflow-hidden">
      {/* Top Status & Navigation Bar */}
      <header className="h-12 shrink-0 bg-terminal-panel border-b border-terminal-border px-3 flex items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-2">
            <Activity className="w-5 h-5 text-terminal-accent" />
            <span className="font-bold text-sm text-white tracking-tight">ApexPaper</span>
            <span className="hidden sm:inline-block text-[10px] px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-400 font-semibold">
              SIMULATOR
            </span>
          </div>

          <nav className="flex items-center gap-1">
            {(
              [
                { id: "terminal", label: "Terminal", icon: ChartIcon },
                { id: "apexpilot", label: "ApexPilot AI", icon: Bot },
                { id: "portfolio", label: "Portfolio", icon: Wallet },
                { id: "analytics", label: "Analytics", icon: BarChart3 },
                { id: "journal", label: "Journal", icon: BookOpen },
                { id: "settings", label: "Settings", icon: Settings },
              ] as const
            ).map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => setNav(item.id)}
                  className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-xs font-medium transition ${
                    nav === item.id
                      ? "bg-terminal-hover text-white"
                      : "text-terminal-muted hover:text-white"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                  <span className="hidden md:inline">{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Account & Feed Status */}
        <div className="flex items-center gap-3 text-xs">
          {liveAccount && (
            <div className="hidden lg:flex items-center gap-4 bg-terminal-bg px-3 py-1 rounded-md border border-terminal-border font-mono">
              <div>
                <span className="text-terminal-muted mr-1.5">Equity:</span>
                <b className="text-white">${liveEquity.toLocaleString(undefined, { maximumFractionDigits: 2 })}</b>
              </div>
              <div>
                <span className="text-terminal-muted mr-1.5">uPnL:</span>
                <b className={liveAccount.unrealized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
                  {liveAccount.unrealized_pnl >= 0 ? "+" : ""}${liveAccount.unrealized_pnl.toFixed(2)}
                </b>
              </div>
              <div>
                <span className="text-terminal-muted mr-1.5">Balance:</span>
                <span>${liveAccount.balance.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
              </div>
              <div>
                <span className="text-terminal-muted mr-1.5">Buying Power:</span>
                <span className="text-terminal-accent">
                  ${liveAccount.buying_power.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </span>
              </div>
            </div>
          )}

          {/* Market Feed Status Badge */}
          <div
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-md border text-[11px] font-mono ${
              wsConnected && health?.connected
                ? health.is_live_market_data
                  ? "bg-emerald-500/10 border-emerald-500/30 text-terminal-bull"
                  : "bg-amber-500/10 border-amber-500/30 text-terminal-warn"
                : "bg-red-500/10 border-red-500/30 text-terminal-bear"
            }`}
            title={`Provider: ${health?.provider_name || "connecting"} | Last tick: ${lastUpdateStr}`}
          >
            {wsConnected && health?.connected ? (
              health.is_live_market_data ? (
                <Wifi className="w-3.5 h-3.5" />
              ) : (
                <AlertTriangle className="w-3.5 h-3.5" />
              )
            ) : (
              <WifiOff className="w-3.5 h-3.5" />
            )}
            <span className="hidden sm:inline">
              {wsConnected && health?.connected
                ? `${health.provider_name.toUpperCase()} · ${lastUpdateStr}`
                : "RECONNECTING"}
            </span>
          </div>

          <div className="relative">
            <button
              onClick={() => {
                setShowNotifs((v) => !v);
                api.markNotificationsRead().catch(() => {});
                setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
              }}
              className="relative p-1.5 rounded-md bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
              title="ApexPilot Notifications"
            >
              <Bell className="w-3.5 h-3.5" />
              {notifications.some((n) => !n.is_read) && (
                <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-terminal-accent" />
              )}
            </button>
            {showNotifs && (
              <div className="absolute right-0 mt-1.5 w-80 z-50 bg-terminal-panel border border-terminal-border rounded-lg shadow-2xl p-2 space-y-1.5 max-h-80 overflow-y-auto text-xs">
                <div className="font-bold text-white px-1 pb-1 border-b border-terminal-border">
                  ApexPilot Notifications
                </div>
                {notifications.length === 0 ? (
                  <div className="text-terminal-muted p-3 text-center">No notifications yet.</div>
                ) : (
                  notifications.map((n) => (
                    <div key={n.id} className="p-2 rounded bg-terminal-bg border border-terminal-border/60">
                      <div className="font-semibold text-white">{n.title}</div>
                      <div className="text-[11px] text-terminal-muted">{n.message}</div>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>

          <button
            onClick={() => {
              setToken(null);
              setUser(null);
            }}
            className="p-1.5 rounded-md bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title={`Sign out (${user.username})`}
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </header>

      {/* Mobile / Tablet Live Account Strip */}
      {liveAccount && (
        <div className="lg:hidden flex items-center justify-between gap-3 px-3 py-1.5 bg-terminal-panel/80 border-b border-terminal-border text-[11px] font-mono">
          <div>
            <span className="text-terminal-muted mr-1">Equity:</span>
            <b className="text-white">${liveEquity.toLocaleString(undefined, { maximumFractionDigits: 2 })}</b>
          </div>
          <div>
            <span className="text-terminal-muted mr-1">uPnL:</span>
            <b className={liveAccount.unrealized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"}>
              {liveAccount.unrealized_pnl >= 0 ? "+" : ""}${liveAccount.unrealized_pnl.toFixed(2)}
            </b>
          </div>
          <div>
            <span className="text-terminal-muted mr-1">BP:</span>
            <span className="text-terminal-accent">
              ${liveAccount.buying_power.toLocaleString(undefined, { maximumFractionDigits: 0 })}
            </span>
          </div>
        </div>
      )}

      {/* Main Content */}
      <main className="flex-1 lg:overflow-hidden">
        {nav === "terminal" && selectedInstrument && activeAccount && (
          <div className="lg:h-full grid grid-cols-1 lg:grid-cols-12 gap-2 p-2">
            {/* Left Watchlist */}
            <div className="lg:col-span-2 h-64 lg:h-full overflow-hidden">
              <Watchlist
                instruments={instruments}
                ticks={ticks}
                selectedSymbol={selectedSymbol}
                onSelect={setSelectedSymbol}
              />
            </div>

            {/* Center Chart + Positions/Orders */}
            <div className="lg:col-span-7 flex flex-col gap-2 h-full overflow-hidden">
              <div className="flex-[3] min-h-[340px] overflow-hidden">
                <CandlestickChart
                  instrument={selectedInstrument}
                  latestTick={ticks[selectedSymbol] || selectedInstrument.tick}
                  activePosition={activePositionForChart}
                  pendingOrders={orders.filter(
                    (o) =>
                      o.symbol === selectedSymbol &&
                      (o.status === "PENDING" || o.status === "PARTIALLY_FILLED")
                  )}
                  botSignals={botSignals}
                />
              </div>
              <div className="flex-[2] min-h-[210px] overflow-hidden">
                <PositionsOrdersPanel
                  positions={livePositions}
                  orders={orders}
                  trades={trades}
                  instruments={instruments}
                  onRefresh={() => refreshAccountData(activeAccount.id)}
                  onSelectSymbol={setSelectedSymbol}
                />
              </div>
            </div>

            {/* Right Order Ticket */}
            <div className="lg:col-span-3 h-full overflow-hidden">
              <OrderPanel
                account={liveAccount || activeAccount}
                instrument={selectedInstrument}
                latestTick={ticks[selectedSymbol] || selectedInstrument.tick}
                fxToUsd={fxRateToUsd(selectedSymbol)}
                simConfig={simConfig}
                onOrderPlaced={() => refreshAccountData(activeAccount.id)}
              />
            </div>
          </div>
        )}

        {nav === "apexpilot" && activeAccount && (
          <ApexPilotView
            activeAccount={liveAccount || activeAccount}
            onSelectSymbolAndOpenChart={(sym) => {
              setSelectedSymbol(sym);
              setNav("terminal");
            }}
          />
        )}

        {nav === "portfolio" && activeAccount && (
          <PortfolioView
            accounts={accounts}
            activeAccount={liveAccount || activeAccount}
            onSelectAccount={(acc) => setActiveAccountId(acc.id)}
            onRefreshAccounts={() => refreshAccountData(activeAccount.id)}
          />
        )}

        {nav === "analytics" && activeAccount && <AnalyticsView accountId={activeAccount.id} />}

        {nav === "journal" && activeAccount && (
          <JournalView trades={trades} onRefresh={() => refreshAccountData(activeAccount.id)} />
        )}

        {nav === "settings" && simConfig && (
          <SettingsView
            config={simConfig}
            health={health}
            onUpdated={(cfg) => setSimConfig(cfg)}
          />
        )}
      </main>

      {toast && (
        <div className="fixed bottom-4 right-4 z-50 max-w-sm bg-terminal-panel border border-terminal-accent rounded-lg shadow-2xl p-3 text-xs">
          <div className="font-bold text-white">{toast.title}</div>
          <div className="text-terminal-muted mt-0.5">{toast.message}</div>
        </div>
      )}
    </div>
  );
}
