"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  CandlestickChart as ChartIcon,
  HelpCircle,
  Layers,
  ListFilter,
  LogOut,
  Menu,
  MessageSquarePlus,
  Settings,
  Shield,
  Wallet,
  Wifi,
  WifiOff,
  AlertTriangle,
  X,
  ChevronRight,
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
import OnboardingTour from "@/components/OnboardingTour";
import FeedbackModal from "@/components/FeedbackModal";
import BetaAdminView from "@/components/BetaAdminView";

type NavTab = "terminal" | "apexpilot" | "portfolio" | "analytics" | "journal" | "settings" | "beta_admin";
type MobileTab = "markets" | "trade" | "positions" | "apexpilot" | "portfolio" | "analytics" | "journal" | "settings" | "beta_admin";

export default function TradingApp() {
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

  const [nav, setNav] = useState<NavTab>("terminal");
  const [mobileTab, setMobileTab] = useState<MobileTab>("trade");
  const [orderSheetOpen, setOrderSheetOpen] = useState(false);
  const [orderSheetSide, setOrderSheetSide] = useState<"BUY" | "SELL">("BUY");
  const [showMobileMenu, setShowMobileMenu] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [showFeedback, setShowFeedback] = useState(false);
  const [lastErrorCtx, setLastErrorCtx] = useState("");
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

    try {
      if (!localStorage.getItem(`apexpaper_onboarded_${user.id}`)) {
        setShowOnboarding(true);
      }
    } catch {
      // ignore
    }
    api.trackBetaEvent("first_chart_viewed", { symbol: selectedSymbol });
  }, [user]);

  useEffect(() => {
    if (user && activeAccountId) {
      refreshAccountData(activeAccountId);
    }
  }, [user, activeAccountId, refreshAccountData]);

  // Active-engagement session heartbeat (does not count idle background tabs)
  useEffect(() => {
    if (!user) return;
    let lastInteraction = Date.now();
    const sessionKey = `sess-${user.id.slice(0, 8)}-${Math.random().toString(36).slice(2, 8)}`;
    const onEngage = () => {
      lastInteraction = Date.now();
    };
    window.addEventListener("pointerdown", onEngage, { passive: true });
    window.addEventListener("keydown", onEngage, { passive: true });

    const sendBeat = (action: string) => {
      const engaged = document.visibilityState === "visible" && Date.now() - lastInteraction < 90000;
      if (!engaged && action !== "session_started") return;
      api.sendSessionHeartbeat({
        session_key: sessionKey,
        current_page: `${nav}/${mobileTab}`,
        last_action: action,
        device: `${window.innerWidth}x${window.innerHeight}`,
      });
    };
    sendBeat("session_started");
    const timer = setInterval(() => sendBeat("active_heartbeat"), 30000);
    return () => {
      clearInterval(timer);
      window.removeEventListener("pointerdown", onEngage);
      window.removeEventListener("keydown", onEngage);
    };
  }, [user, nav, mobileTab]);

  // WebSocket live stream with auto-reconnect & missed-event recovery
  useEffect(() => {
    if (!user) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    let pingTimer: ReturnType<typeof setInterval>;
    let hadConnectedOnce = false;

    const connect = () => {
      if (!alive) return;
      const token = getToken();
      const wsEndpoint = token ? `${WS_URL}?token=${encodeURIComponent(token)}` : WS_URL;
      const ws = new WebSocket(wsEndpoint);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
        if (hadConnectedOnce) {
          const targetId = activeAccountIdRef.current;
          if (targetId) refreshAccountData(targetId);
          api.getBotSignals().then(setBotSignals).catch(() => {});
          api.getBotNotifications().then(setNotifications).catch(() => {});
        }
        hadConnectedOnce = true;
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

  const pendingOrdersForChart = useMemo(
    () =>
      orders.filter(
        (o) =>
          o.symbol === selectedSymbol &&
          (o.status === "PENDING" || o.status === "PARTIALLY_FILLED")
      ),
    [orders, selectedSymbol]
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

  const activeTick = selectedInstrument ? ticks[selectedSymbol] || selectedInstrument.tick : null;

  return (
    <div className="h-[100dvh] flex flex-col bg-terminal-bg text-terminal-text overflow-hidden">
      {/* Top Status & Navigation Bar */}
      <header className="h-12 pt-safe shrink-0 bg-terminal-panel/95 backdrop-blur-md border-b border-terminal-border px-3 flex items-center justify-between gap-2 z-30">
        <div className="flex items-center gap-4 min-w-0">
          <div className="flex items-center gap-2 shrink-0">
            <div className="w-7 h-7 rounded-lg bg-terminal-accent/15 border border-terminal-accent/30 flex items-center justify-center">
              <Activity className="w-4 h-4 text-terminal-accent" />
            </div>
            <span className="font-bold text-sm text-white tracking-tight">ApexPaper</span>
            <span className="hidden 2xl:inline-block text-[9px] px-1.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-400 font-semibold">
              SIM
            </span>
          </div>

          <nav className="hidden lg:flex items-center gap-0.5 shrink-0">
            {[
              { id: "terminal" as const, label: "Terminal", icon: ChartIcon },
              { id: "apexpilot" as const, label: "ApexPilot AI", icon: Bot },
              { id: "portfolio" as const, label: "Portfolio", icon: Wallet },
              { id: "analytics" as const, label: "Analytics", icon: BarChart3 },
              { id: "journal" as const, label: "Journal", icon: BookOpen },
              { id: "settings" as const, label: "Settings", icon: Settings },
              ...(user.is_admin ? [{ id: "beta_admin" as const, label: "Beta Admin", icon: Shield }] : []),
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    setShowNotifs(false);
                    setNav(item.id);
                    api.trackBetaEvent("feature_used", { feature: item.id });
                  }}
                  className={`flex items-center gap-1.5 px-2 xl:px-2.5 py-1.5 rounded-md text-xs font-medium whitespace-nowrap transition ${
                    nav === item.id
                      ? "bg-terminal-hover text-white"
                      : "text-terminal-muted hover:text-white"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5 shrink-0" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* Account & Feed Status */}
        <div className="flex items-center gap-2 text-xs shrink-0">
          {liveAccount && (
            <button
              type="button"
              onClick={() => {
                setShowNotifs(false);
                setMobileTab("portfolio");
              }}
              className="flex lg:hidden items-center gap-2 bg-terminal-bg px-2.5 py-1 rounded-full border border-terminal-border font-mono text-[11px] whitespace-nowrap"
            >
              <span className="font-bold text-white">
                ${liveEquity.toLocaleString(undefined, { maximumFractionDigits: 0 })}
              </span>
              <span
                className={`font-semibold ${
                  liveAccount.unrealized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                }`}
              >
                {liveAccount.unrealized_pnl >= 0 ? "+" : ""}${liveAccount.unrealized_pnl.toFixed(0)}
              </span>
            </button>
          )}
          {liveAccount && (
            <div className="hidden lg:flex items-center gap-3 bg-terminal-bg px-2.5 py-1 rounded-md border border-terminal-border font-mono whitespace-nowrap">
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
              <div className="hidden 2xl:block">
                <span className="text-terminal-muted mr-1">Balance:</span>
                <span>${liveAccount.balance.toLocaleString(undefined, { maximumFractionDigits: 2 })}</span>
              </div>
              <div className="hidden 2xl:block">
                <span className="text-terminal-muted mr-1">BP:</span>
                <span className="text-terminal-accent">
                  ${liveAccount.buying_power.toLocaleString(undefined, { maximumFractionDigits: 0 })}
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

          {user.is_admin && (
            <Link
              href="/founder"
              className="hidden sm:flex items-center gap-1 px-2 py-1 rounded-md bg-terminal-accent/15 border border-terminal-accent/40 text-terminal-accent hover:bg-terminal-accent/25 text-[11px] font-bold whitespace-nowrap"
              title="Open Founder Control Center"
            >
              <Shield className="w-3 h-3" />
              <span>Founder</span>
            </Link>
          )}

          <button
            onClick={() => setShowFeedback(true)}
            className="hidden sm:flex p-1.5 rounded-md bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title="Beta Feedback & Support"
          >
            <MessageSquarePlus className="w-3.5 h-3.5" />
          </button>

          <button
            onClick={() => setShowOnboarding(true)}
            className="hidden sm:flex p-1.5 rounded-md bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title="Quick Onboarding Guide"
          >
            <HelpCircle className="w-3.5 h-3.5" />
          </button>

          <button
            onClick={() => {
              setToken(null);
              setUser(null);
            }}
            className="hidden lg:flex p-1.5 rounded-md bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title={`Sign out (${user.username})`}
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>

          <button
            onClick={() => {
              setShowNotifs(false);
              setShowMobileMenu(true);
            }}
            className="lg:hidden p-1.5 rounded-md bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
            title="Menu"
            aria-label="Open menu"
          >
            <Menu className="w-4 h-4" />
          </button>
        </div>
      </header>

      <main className="flex-1 flex flex-col overflow-hidden">
      {/* ==================== MOBILE NATIVE APP SHELL (< lg) ==================== */}
      <div className="lg:hidden flex-1 flex flex-col overflow-hidden pb-16">
        {mobileTab === "markets" && (
          <div className="flex-1 p-2 overflow-hidden">
            <Watchlist
              instruments={instruments}
              ticks={ticks}
              selectedSymbol={selectedSymbol}
              onSelect={(sym) => {
                setSelectedSymbol(sym);
                setMobileTab("trade");
                api.trackBetaEvent("first_market_opened", { symbol: sym });
                api.trackBetaEvent("first_chart_viewed", { symbol: sym });
              }}
            />
          </div>
        )}

        {mobileTab === "trade" && selectedInstrument && activeAccount && (
          <div className="flex-1 flex flex-col overflow-hidden">
            {/* Compact Symbol Switcher Header */}
            <div className="px-3 py-2 bg-terminal-panel/90 border-b border-terminal-border flex items-center justify-between gap-2 shrink-0">
              <button
                type="button"
                onClick={() => setMobileTab("markets")}
                className="flex items-center gap-2 min-w-0 text-left"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span className="font-bold text-sm text-white truncate">
                      {selectedInstrument.symbol}
                    </span>
                    <span className="text-[9px] px-1.5 py-0.5 rounded bg-terminal-bg border border-terminal-border text-terminal-muted">
                      {selectedInstrument.exchange}
                    </span>
                    {activeTick && (
                      <span
                        className={`text-[9px] px-1.5 py-0.5 rounded font-semibold ${
                          activeTick.feed_status === "LIVE"
                            ? "bg-emerald-500/15 text-emerald-400"
                            : activeTick.feed_status === "DERIVED"
                            ? "bg-amber-500/15 text-amber-400"
                            : "bg-sky-500/15 text-sky-400"
                        }`}
                      >
                        {activeTick.feed_status}
                      </span>
                    )}
                  </div>
                  <div className="text-[10px] text-terminal-accent flex items-center gap-0.5">
                    <span>Tap to switch market</span>
                    <ChevronRight className="w-3 h-3" />
                  </div>
                </div>
              </button>

              {activeTick && (
                <div className="text-right shrink-0">
                  <div className="font-mono font-bold text-sm text-white">
                    {selectedInstrument.quote_asset === "INR"
                      ? "₹"
                      : selectedInstrument.quote_asset === "JPY"
                      ? "¥"
                      : "$"}
                    {activeTick.price.toLocaleString(undefined, {
                      minimumFractionDigits: selectedInstrument.price_precision,
                      maximumFractionDigits: selectedInstrument.price_precision,
                    })}
                  </div>
                  <div
                    className={`text-[10px] font-mono font-semibold ${
                      activeTick.change_24h_pct >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                    }`}
                  >
                    {activeTick.change_24h_pct >= 0 ? "+" : ""}
                    {activeTick.change_24h_pct.toFixed(2)}%
                  </div>
                </div>
              )}
            </div>

            {/* Full-height Chart */}
            <div className="flex-1 min-h-[300px] p-1.5 overflow-hidden">
              <CandlestickChart
                instrument={selectedInstrument}
                latestTick={activeTick}
                activePosition={activePositionForChart}
                pendingOrders={orders.filter(
                  (o) =>
                    o.symbol === selectedSymbol &&
                    (o.status === "PENDING" || o.status === "PARTIALLY_FILLED")
                )}
                botSignals={botSignals}
                hideSymbolHeader={true}
              />
            </div>

            {/* Sticky Native Buy / Sell Action Bar */}
            <div className="shrink-0 px-3 py-2.5 bg-terminal-panel/95 backdrop-blur-md border-t border-terminal-border flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => {
                  setOrderSheetSide("BUY");
                  setOrderSheetOpen(true);
                }}
                className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-emerald-600 to-emerald-500 hover:from-emerald-500 hover:to-emerald-400 active:scale-[0.98] text-white font-bold text-xs shadow-lg shadow-emerald-950/50 transition flex flex-col items-center"
              >
                <span>BUY / LONG</span>
                {activeTick && (
                  <span className="text-[10px] font-mono opacity-85">
                    {activeTick.ask.toFixed(selectedInstrument.price_precision)}
                  </span>
                )}
              </button>

              <button
                type="button"
                onClick={() => {
                  setOrderSheetSide("SELL");
                  setOrderSheetOpen(true);
                }}
                className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-red-600 to-rose-500 hover:from-red-500 hover:to-rose-400 active:scale-[0.98] text-white font-bold text-xs shadow-lg shadow-red-950/50 transition flex flex-col items-center"
              >
                <span>SELL / SHORT</span>
                {activeTick && (
                  <span className="text-[10px] font-mono opacity-85">
                    {activeTick.bid.toFixed(selectedInstrument.price_precision)}
                  </span>
                )}
              </button>
            </div>
          </div>
        )}

        {mobileTab === "positions" && activeAccount && (
          <div className="flex-1 flex flex-col gap-2 p-2 overflow-hidden">
            {liveAccount && (
              <div className="grid grid-cols-3 gap-2 bg-terminal-panel border border-terminal-border rounded-xl p-2.5 shrink-0 text-center">
                <div>
                  <div className="text-[10px] text-terminal-muted uppercase">Equity</div>
                  <div className="font-mono font-bold text-xs text-white">
                    ${liveEquity.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-terminal-muted uppercase">Live uPnL</div>
                  <div
                    className={`font-mono font-bold text-xs ${
                      liveAccount.unrealized_pnl >= 0 ? "text-terminal-bull" : "text-terminal-bear"
                    }`}
                  >
                    {liveAccount.unrealized_pnl >= 0 ? "+" : ""}$
                    {liveAccount.unrealized_pnl.toFixed(2)}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-terminal-muted uppercase">Buying Power</div>
                  <div className="font-mono font-bold text-xs text-terminal-accent">
                    ${liveAccount.buying_power.toLocaleString(undefined, { maximumFractionDigits: 0 })}
                  </div>
                </div>
              </div>
            )}
            <div className="flex-1 min-h-0 overflow-hidden">
              <PositionsOrdersPanel
                positions={livePositions}
                orders={orders}
                trades={trades}
                instruments={instruments}
                onRefresh={() => refreshAccountData(activeAccount.id)}
                onSelectSymbol={(sym) => {
                  setSelectedSymbol(sym);
                  setMobileTab("trade");
                }}
              />
            </div>
          </div>
        )}

        {mobileTab === "apexpilot" && activeAccount && (
          <div className="flex-1 overflow-y-auto">
            <ApexPilotView
              activeAccount={liveAccount || activeAccount}
              onSelectSymbolAndOpenChart={(sym) => {
                setSelectedSymbol(sym);
                setMobileTab("trade");
              }}
            />
          </div>
        )}

        {(mobileTab === "portfolio" ||
          mobileTab === "analytics" ||
          mobileTab === "journal" ||
          mobileTab === "settings" ||
          mobileTab === "beta_admin") &&
          activeAccount && (
            <div className="flex-1 flex flex-col overflow-hidden">
              {/* Mobile Account Sub-Nav Pills */}
              <div className="px-2 py-2 bg-terminal-panel/80 border-b border-terminal-border flex items-center gap-1.5 overflow-x-auto no-scrollbar shrink-0">
                {[
                  { id: "portfolio" as const, label: "Portfolio" },
                  { id: "analytics" as const, label: "Analytics" },
                  { id: "journal" as const, label: "Journal" },
                  { id: "settings" as const, label: "Settings" },
                  ...(user.is_admin ? [{ id: "beta_admin" as const, label: "Beta Admin" }] : []),
                ].map((sub) => (
                  <button
                    key={sub.id}
                    type="button"
                    onClick={() => {
                      setMobileTab(sub.id);
                      api.trackBetaEvent("feature_used", { feature: sub.id });
                    }}
                    className={`px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap transition ${
                      mobileTab === sub.id
                        ? "bg-terminal-accent text-white"
                        : "bg-terminal-bg text-terminal-muted border border-terminal-border"
                    }`}
                  >
                    {sub.label}
                  </button>
                ))}
              </div>

              <div className="flex-1 overflow-y-auto">
                {mobileTab === "portfolio" && (
                  <PortfolioView
                    accounts={accounts}
                    activeAccount={liveAccount || activeAccount}
                    onSelectAccount={(acc) => setActiveAccountId(acc.id)}
                    onRefreshAccounts={() => refreshAccountData(activeAccount.id)}
                  />
                )}
                {mobileTab === "analytics" && <AnalyticsView accountId={activeAccount.id} />}
                {mobileTab === "journal" && (
                  <JournalView
                    trades={trades}
                    onRefresh={() => refreshAccountData(activeAccount.id)}
                  />
                )}
                {mobileTab === "settings" && simConfig && (
                  <SettingsView
                    config={simConfig}
                    health={health}
                    onUpdated={(cfg) => setSimConfig(cfg)}
                  />
                )}
                {mobileTab === "beta_admin" && user.is_admin && <BetaAdminView />}
              </div>
            </div>
          )}
      </div>

      {/* ==================== DESKTOP PRO TERMINAL (lg+) ==================== */}
      <div className="hidden lg:block flex-1 overflow-hidden">
        {nav === "terminal" && selectedInstrument && activeAccount && (
          <div className="h-full grid grid-cols-12 gap-2 p-2">
            {/* Left Watchlist */}
            <div className="col-span-3 2xl:col-span-2 h-full overflow-hidden">
              <Watchlist
                instruments={instruments}
                ticks={ticks}
                selectedSymbol={selectedSymbol}
                onSelect={setSelectedSymbol}
              />
            </div>

            {/* Center Chart + Positions/Orders */}
            <div className="col-span-6 2xl:col-span-7 flex flex-col gap-2 h-full overflow-hidden">
              <div className="flex-[3] min-h-[340px] overflow-hidden">
                <CandlestickChart
                  instrument={selectedInstrument}
                  latestTick={activeTick}
                  activePosition={activePositionForChart}
                  pendingOrders={pendingOrdersForChart}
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
            <div className="col-span-3 h-full overflow-hidden">
              <OrderPanel
                account={liveAccount || activeAccount}
                instrument={selectedInstrument}
                latestTick={activeTick}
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

        {nav === "beta_admin" && user.is_admin && <BetaAdminView />}
      </div>
      </main>

      {/* ==================== MOBILE NATIVE BOTTOM NAVIGATION ==================== */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-40 bg-[#0d121b]/95 backdrop-blur-xl border-t border-terminal-border px-1 pt-1.5 pb-safe flex items-center justify-around">
        {(
          [
            { id: "markets", label: "Markets", icon: ListFilter },
            { id: "trade", label: "Trade", icon: ChartIcon },
            {
              id: "positions",
              label: "Positions",
              icon: Layers,
              badge: livePositions.length > 0 ? livePositions.length : undefined,
            },
            { id: "apexpilot", label: "AI Bots", icon: Bot },
            { id: "portfolio", label: "Account", icon: Wallet },
          ] as { id: MobileTab; label: string; icon: any; badge?: number }[]
        ).map((tab) => {
          const Icon = tab.icon;
          const isActive =
            mobileTab === tab.id ||
            (tab.id === "portfolio" &&
              (mobileTab === "analytics" || mobileTab === "journal" || mobileTab === "settings"));
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                setShowNotifs(false);
                setMobileTab(tab.id);
              }}
              className={`relative flex flex-col items-center justify-center gap-0.5 px-3 py-1 rounded-xl transition ${
                isActive ? "text-terminal-accent" : "text-terminal-muted hover:text-white"
              }`}
            >
              <div
                className={`p-1 rounded-lg transition ${
                  isActive ? "bg-terminal-accent/15" : ""
                }`}
              >
                <Icon className="w-4 h-4" />
              </div>
              <span className="text-[10px] font-semibold">{tab.label}</span>
              {tab.badge !== undefined && (
                <span className="absolute top-0.5 right-2 min-w-[15px] h-[15px] px-1 rounded-full bg-terminal-accent text-white text-[9px] font-bold flex items-center justify-center">
                  {tab.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* ==================== MOBILE ORDER BOTTOM SHEET ==================== */}
      {orderSheetOpen && selectedInstrument && activeAccount && (
        <div
          className="lg:hidden fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end"
          onClick={() => setOrderSheetOpen(false)}
        >
          <div
            className="w-full max-h-[88dvh] bg-terminal-panel border-t border-terminal-border rounded-t-2xl flex flex-col overflow-hidden pb-safe"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="pt-2 pb-1 flex justify-center shrink-0">
              <div className="w-10 h-1 rounded-full bg-terminal-border" />
            </div>
            <div className="px-4 py-2 border-b border-terminal-border flex items-center justify-between shrink-0">
              <div>
                <div className="font-bold text-sm text-white">
                  Place Order · {selectedInstrument.symbol}
                </div>
                <div className="text-[11px] text-terminal-muted">{selectedInstrument.name}</div>
              </div>
              <button
                type="button"
                onClick={() => setOrderSheetOpen(false)}
                className="p-1.5 rounded-lg bg-terminal-bg border border-terminal-border text-terminal-muted hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex-1 min-h-0 overflow-y-auto p-2 flex flex-col">
              <OrderPanel
                account={liveAccount || activeAccount}
                instrument={selectedInstrument}
                latestTick={activeTick}
                fxToUsd={fxRateToUsd(selectedSymbol)}
                simConfig={simConfig}
                initialSide={orderSheetSide}
                onOrderPlaced={() => {
                  refreshAccountData(activeAccount.id);
                  setOrderSheetOpen(false);
                  api.trackBetaEvent("first_paper_trade_placed", { symbol: selectedSymbol });
                }}
              />
            </div>
          </div>
        </div>
      )}

      {/* ==================== MOBILE MORE MENU SHEET ==================== */}
      {showMobileMenu && (
        <div
          className="lg:hidden fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-end"
          onClick={() => setShowMobileMenu(false)}
        >
          <div
            className="w-full bg-terminal-panel border-t border-terminal-border rounded-t-2xl p-4 space-y-3 pb-safe"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between pb-2 border-b border-terminal-border">
              <div>
                <div className="font-bold text-sm text-white">{user.username}</div>
                <div className="text-[11px] text-terminal-muted">{user.email}</div>
              </div>
              <button
                type="button"
                onClick={() => setShowMobileMenu(false)}
                aria-label="Close menu"
                className="p-1.5 rounded-lg bg-terminal-bg border border-terminal-border text-terminal-muted"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2">
              {[
                { id: "analytics" as const, label: "Analytics", icon: BarChart3 },
                { id: "journal" as const, label: "Trade Journal", icon: BookOpen },
                { id: "settings" as const, label: "Sim Settings", icon: Settings },
                { id: "portfolio" as const, label: "Accounts", icon: Wallet },
                ...(user.is_admin ? [{ id: "beta_admin" as const, label: "Beta Admin", icon: Shield }] : []),
              ].map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setMobileTab(item.id);
                      setShowMobileMenu(false);
                      api.trackBetaEvent("feature_used", { feature: item.id });
                    }}
                    className="flex items-center gap-2.5 p-3 rounded-xl bg-terminal-bg border border-terminal-border text-xs font-semibold text-white hover:border-terminal-accent"
                  >
                    <Icon className="w-4 h-4 text-terminal-accent" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => {
                  setShowMobileMenu(false);
                  setShowFeedback(true);
                }}
                className="flex items-center justify-center gap-2 p-2.5 rounded-xl bg-terminal-bg border border-terminal-border text-xs font-semibold text-white hover:border-terminal-accent"
              >
                <MessageSquarePlus className="w-4 h-4 text-terminal-accent" />
                <span>Feedback / Bug</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setShowMobileMenu(false);
                  setShowOnboarding(true);
                }}
                className="flex items-center justify-center gap-2 p-2.5 rounded-xl bg-terminal-bg border border-terminal-border text-xs font-semibold text-white hover:border-terminal-accent"
              >
                <HelpCircle className="w-4 h-4 text-terminal-accent" />
                <span>Quick Guide</span>
              </button>
            </div>

            <button
              type="button"
              onClick={() => {
                setShowMobileMenu(false);
                setToken(null);
                setUser(null);
              }}
              className="w-full py-2.5 rounded-xl bg-red-500/10 border border-red-500/30 text-red-400 text-xs font-bold flex items-center justify-center gap-2"
            >
              <LogOut className="w-4 h-4" />
              <span>Sign Out</span>
            </button>
          </div>
        </div>
      )}

      {showOnboarding && (
        <OnboardingTour
          onComplete={() => {
            setShowOnboarding(false);
            try {
              localStorage.setItem(`apexpaper_onboarded_${user.id}`, "1");
            } catch {}
            api.trackBetaEvent("onboarding_completed");
          }}
          onSkip={() => {
            setShowOnboarding(false);
            try {
              localStorage.setItem(`apexpaper_onboarded_${user.id}`, "1");
            } catch {}
            api.trackBetaEvent("onboarding_skipped");
          }}
          onNavigateTarget={(target) => {
            if (target === "markets") {
              setMobileTab("markets");
              setNav("terminal");
            } else if (target === "trade") {
              setMobileTab("trade");
              setNav("terminal");
            } else if (target === "apexpilot") {
              setMobileTab("apexpilot");
              setNav("apexpilot");
            } else if (target === "analytics") {
              setMobileTab("analytics");
              setNav("analytics");
            }
          }}
        />
      )}

      {showFeedback && (
        <FeedbackModal
          currentPage={`${nav}/${mobileTab}`}
          lastErrorContext={lastErrorCtx}
          onClose={() => setShowFeedback(false)}
        />
      )}

      {toast && (
        <div className="fixed bottom-20 lg:bottom-4 right-4 z-50 max-w-sm bg-terminal-panel border border-terminal-accent rounded-lg shadow-2xl p-3 text-xs">
          <div className="font-bold text-white">{toast.title}</div>
          <div className="text-terminal-muted mt-0.5">{toast.message}</div>
        </div>
      )}
    </div>
  );
}
