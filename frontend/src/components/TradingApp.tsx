"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import {
  Activity,
  BarChart3,
  Bell,
  BookMarked,
  BookOpen,
  Bot,
  CandlestickChart as ChartIcon,
  FlaskConical,
  HelpCircle,
  Home,
  Layers,
  ListFilter,
  LogOut,
  Menu,
  MessageSquarePlus,
  Settings,
  Shield,
  Sparkles,
  Wallet,
  Wifi,
  WifiOff,
  AlertTriangle,
  X,
  ChevronRight,
  Compass,
  GraduationCap,
} from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/hooks/useAuth";
import { useExperienceMode } from "@/hooks/useExperienceMode";
import { useMarketStream } from "@/hooks/useMarketStream";
import { useAccountState } from "@/hooks/useAccountState";
import { useBotEvents } from "@/hooks/useBotEvents";
import AuthScreen from "@/components/AuthScreen";
import GlobalCommandBar, { V2NavTab } from "@/components/ui/GlobalCommandBar";
import HomeView from "@/components/v2/HomeView";

function ViewLoader() {
  return (
    <div className="flex-1 flex items-center justify-center p-8 text-xs text-slate-400">
      <div className="flex items-center gap-2">
        <div className="w-3.5 h-3.5 rounded-full border-2 border-emerald-500 border-t-transparent animate-spin" />
        <span>Loading workspace...</span>
      </div>
    </div>
  );
}

const Watchlist = dynamic(() => import("@/components/Watchlist"), { loading: ViewLoader });
const CandlestickChart = dynamic(() => import("@/components/CandlestickChart"), { ssr: false, loading: ViewLoader });
const OrderPanel = dynamic(() => import("@/components/OrderPanel"), { loading: ViewLoader });
const PositionsOrdersPanel = dynamic(() => import("@/components/PositionsOrdersPanel"), { loading: ViewLoader });
const AnalyticsView = dynamic(() => import("@/components/AnalyticsView"), { loading: ViewLoader });
const JournalView = dynamic(() => import("@/components/JournalView"), { loading: ViewLoader });
const PortfolioView = dynamic(() => import("@/components/PortfolioView"), { loading: ViewLoader });
const SettingsView = dynamic(() => import("@/components/SettingsView"), { loading: ViewLoader });
const OnboardingTour = dynamic(() => import("@/components/OnboardingTour"), { ssr: false });
const FeedbackModal = dynamic(() => import("@/components/FeedbackModal"), { ssr: false });
const BetaAdminView = dynamic(() => import("@/components/BetaAdminView"), { loading: ViewLoader });
const StrategyLabView = dynamic(() => import("@/components/v2/StrategyLabView"), { ssr: false, loading: ViewLoader });
const BacktestCenterView = dynamic(() => import("@/components/v2/BacktestCenterView"), { loading: ViewLoader });
const BotControlCenterView = dynamic(() => import("@/components/v2/BotControlCenterView"), { loading: ViewLoader });
const ApexPilotCopilotView = dynamic(() => import("@/components/v2/ApexPilotCopilotView"), { loading: ViewLoader });
const MarketplaceView = dynamic(() => import("@/components/v2/MarketplaceView"), { loading: ViewLoader });
const MarketsView = dynamic(() => import("@/components/v2/MarketsView"), { loading: ViewLoader });
const MyStrategiesView = dynamic(() => import("@/components/v2/MyStrategiesView"), { loading: ViewLoader });
const LearnView = dynamic(() => import("@/components/v2/LearnView"), { loading: ViewLoader });

type NavTab = V2NavTab | "portfolio" | "beta_admin";
type MobileTab =
  | "markets"
  | "trade"
  | "positions"
  | "apexpilot"
  | "strategy_lab"
  | "backtest"
  | "bots"
  | "marketplace"
  | "portfolio"
  | "analytics"
  | "journal"
  | "settings"
  | "beta_admin";

export default function TradingApp() {
  const { user, setUser, authChecked, logout } = useAuth();
  const { experienceMode, isBeginner, setExperienceMode } = useExperienceMode();

  const [nav, setNav] = useState<NavTab>("home");
  const [mobileTab, setMobileTab] = useState<MobileTab>("trade");
  const [orderSheetOpen, setOrderSheetOpen] = useState(false);
  const [orderSheetSide, setOrderSheetSide] = useState<"BUY" | "SELL">("BUY");
  const [showMobileMenu, setShowMobileMenu] = useState(false);
  const [showOnboarding, setShowOnboarding] = useState(false);
  const [showFeedback, setShowFeedback] = useState(false);
  const [lastErrorCtx] = useState("");
  const [selectedSymbol, setSelectedSymbol] = useState<string>("BTC-USD");
  const [showNotifs, setShowNotifs] = useState(false);
  const [prefillPrompt, setPrefillPrompt] = useState<string>("");

  const {
    botSignals,
    notifications,
    toast,
    pushSignal,
    pushNotification,
    refreshBotEvents,
    markAllRead,
  } = useBotEvents();

  const refreshAccountRef = React.useRef<(accId: string) => void>(() => {});
  const activeAccIdRef = React.useRef<string>("");

  const { instruments, ticks, health, wsConnected, initMarketSnapshot } = useMarketStream(user, {
    onAccountUpdate: (accountId) => {
      if (activeAccIdRef.current && accountId === activeAccIdRef.current) {
        refreshAccountRef.current(activeAccIdRef.current);
      }
    },
    onBotSignal: pushSignal,
    onBotNotification: pushNotification,
    onReconnect: () => {
      if (activeAccIdRef.current) refreshAccountRef.current(activeAccIdRef.current);
      refreshBotEvents();
    },
  });

  const {
    accounts,
    setAccounts,
    activeAccountId,
    setActiveAccountId,
    activeAccount,
    orders,
    trades,
    simConfig,
    setSimConfig,
    livePositions,
    liveAccount,
    refreshAccountData,
  } = useAccountState(instruments, ticks);

  refreshAccountRef.current = refreshAccountData;
  activeAccIdRef.current = activeAccountId;

  // Load initial data after login
  useEffect(() => {
    if (!user) return;
    Promise.all([
      initMarketSnapshot(),
      api.getAccounts(),
      api.getConfig(),
      refreshBotEvents(),
    ])
      .then(([, accs, cfg]) => {
        setSimConfig(cfg);
        setAccounts(accs);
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

  const navPageRef = useRef(`${nav}/${mobileTab}`);
  navPageRef.current = `${nav}/${mobileTab}`;

  // Active-engagement session heartbeat (stable across tab switches)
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
        current_page: navPageRef.current,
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
  }, [user]);

  const selectedInstrument = useMemo(
    () => instruments.find((i) => i.symbol === selectedSymbol) || instruments[0] || null,
    [instruments, selectedSymbol]
  );

  const fxRateToUsd = useCallback(
    (symbol: string) => {
      const inst = instruments.find((i) => i.symbol === symbol);
      const qc = inst?.quote_asset || "USD";
      if (qc === "USD") return 1;
      if (qc === "INR") return 1 / (ticks["USD-INR"]?.price || 84.55);
      if (qc === "JPY") return 1 / (ticks["USD-JPY"]?.price || 150.4);
      return 1;
    },
    [instruments, ticks]
  );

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
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={() => setNav("home")}
            className="flex items-center gap-2 shrink-0"
          >
            <div className="w-7 h-7 rounded-lg bg-terminal-accent/15 border border-terminal-accent/30 flex items-center justify-center">
              <Activity className="w-4 h-4 text-terminal-accent" />
            </div>
            <span className="font-bold text-sm text-white tracking-tight">ApexPaper</span>
            <span className="hidden sm:inline-block text-[10px] px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/30 text-amber-300 font-semibold">
              VIRTUAL MONEY
            </span>
          </button>

          {/* Beginner / Advanced Experience Mode Switch */}
          <div className="hidden md:flex items-center bg-terminal-bg border border-terminal-border rounded-lg p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setExperienceMode("beginner")}
              className={`px-2.5 py-1 rounded-md font-semibold transition ${
                isBeginner ? "bg-emerald-600 text-white" : "text-terminal-muted hover:text-white"
              }`}
            >
              Beginner
            </button>
            <button
              type="button"
              onClick={() => setExperienceMode("advanced")}
              className={`px-2.5 py-1 rounded-md font-semibold transition ${
                !isBeginner ? "bg-terminal-accent text-white" : "text-terminal-muted hover:text-white"
              }`}
            >
              Advanced
            </button>
          </div>

          <button
            type="button"
            onClick={() => setNav("learn")}
            className="hidden md:inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-xs text-white"
            title="Help & Trading Guide"
          >
            <HelpCircle className="w-3.5 h-3.5 text-terminal-accent" />
            <span>Help</span>
          </button>
        </div>

        {/* Global AI Command Bar */}
        <GlobalCommandBar
          instruments={instruments}
          onNavigate={(t) => setNav(t)}
          onSelectSymbol={setSelectedSymbol}
          onPrefillStrategyPrompt={(p) => setPrefillPrompt(p)}
        />

        {/* Account & Feed Status */}
        <div className="flex items-center gap-1.5 text-xs shrink-0">
          {accounts.length > 0 && activeAccount && (
            <select
              value={activeAccount.id}
              onChange={(e) => setActiveAccountId(e.target.value)}
              aria-label="Select trading account"
              className="hidden 2xl:block h-7 px-2 rounded-md bg-terminal-bg border border-terminal-border text-xs text-white max-w-[130px] truncate"
            >
              {accounts.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          )}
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
                markAllRead().catch(() => {});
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
            onClick={logout}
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
                pendingOrders={pendingOrdersForChart}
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
            <BotControlCenterView
              activeAccount={liveAccount || activeAccount}
              onSelectSymbolAndOpenChart={(sym) => {
                setSelectedSymbol(sym);
                setMobileTab("trade");
              }}
            />
          </div>
        )}

        {mobileTab === "strategy_lab" && (
          <div className="flex-1 overflow-y-auto">
            <StrategyLabView
              instruments={instruments}
              initialPrompt={prefillPrompt}
              onSendToBacktest={() => setMobileTab("backtest")}
            />
          </div>
        )}

        {mobileTab === "backtest" && (
          <div className="flex-1 overflow-y-auto">
            <BacktestCenterView instruments={instruments} />
          </div>
        )}

        {mobileTab === "marketplace" && (
          <div className="flex-1 overflow-y-auto">
            <MarketplaceView />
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
      <div className="hidden lg:flex flex-1 overflow-hidden">
        {/* Clean Beginner-First Left Sidebar */}
        <aside className="w-52 shrink-0 bg-[#0b0f17] border-r border-terminal-border flex flex-col justify-between p-2.5 overflow-y-auto">
          <div className="space-y-1">
            {[
              { id: "home" as const, label: "Home", icon: Home },
              { id: "markets" as const, label: "Markets", icon: Compass },
              { id: "my_strategies" as const, label: "My Strategies", icon: BookMarked },
              { id: "strategy_lab" as const, label: "Strategy Builder", icon: Layers },
              { id: "backtest" as const, label: "Backtesting", icon: FlaskConical },
              { id: "terminal" as const, label: "Paper Trading", icon: ChartIcon },
              { id: "bots" as const, label: "My Bots", icon: Bot },
              { id: "portfolio" as const, label: "Portfolio", icon: Wallet },
              { id: "analytics" as const, label: "Performance", icon: BarChart3 },
              { id: "learn" as const, label: "Learn", icon: GraduationCap },
              { id: "settings" as const, label: "Settings", icon: Settings },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setShowNotifs(false);
                    setNav(item.id);
                    api.trackBetaEvent("feature_used", { feature: item.id });
                  }}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition ${
                    nav === item.id
                      ? "bg-terminal-accent/20 text-white border border-terminal-accent/40 font-semibold"
                      : "text-terminal-muted hover:text-white hover:bg-[#141b29]"
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}

            <div className="pt-2 mt-2 border-t border-terminal-border/60 space-y-1">
              <button
                type="button"
                onClick={() => setNav("copilot")}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition ${
                  nav === "copilot"
                    ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 font-semibold"
                    : "text-terminal-muted hover:text-white hover:bg-[#141b29]"
                }`}
              >
                <Sparkles className="w-4 h-4 shrink-0 text-emerald-400" />
                <span>AI Copilot</span>
              </button>
              <button
                type="button"
                onClick={() => setNav("journal")}
                className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition ${
                  nav === "journal"
                    ? "bg-terminal-accent/20 text-white border border-terminal-accent/40 font-semibold"
                    : "text-terminal-muted hover:text-white hover:bg-[#141b29]"
                }`}
              >
                <BookOpen className="w-4 h-4 shrink-0" />
                <span>Trade Journal</span>
              </button>
              {user.is_admin && (
                <button
                  type="button"
                  onClick={() => setNav("beta_admin")}
                  className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition ${
                    nav === "beta_admin"
                      ? "bg-terminal-accent/20 text-white border border-terminal-accent/40 font-semibold"
                      : "text-terminal-muted hover:text-white hover:bg-[#141b29]"
                  }`}
                >
                  <Shield className="w-4 h-4 shrink-0" />
                  <span>Beta Admin</span>
                </button>
              )}
            </div>
          </div>

          <div className="pt-2 border-t border-terminal-border/60 space-y-1.5">
            <button
              type="button"
              onClick={() => setShowOnboarding(true)}
              className="w-full flex items-center gap-2 px-3 py-2 rounded-lg bg-[#141b29] hover:bg-[#1b2436] border border-[#1e293b] text-xs text-white"
            >
              <HelpCircle className="w-4 h-4 text-terminal-accent" />
              <span>Welcome Guide</span>
            </button>
          </div>
        </aside>

        <div className="flex-1 overflow-hidden">
          {nav === "home" && (
            <HomeView
              activeAccount={liveAccount || activeAccount}
              liveEquity={liveEquity}
              dailyPnl={liveAccount?.daily_pnl ?? 0}
              positions={livePositions}
              instruments={instruments}
              ticks={ticks}
              isBeginner={isBeginner}
              onNavigate={(t) => setNav(t === "backtesting" ? "backtest" : t === "strategy_builder" ? "strategy_lab" : (t as NavTab))}
              onSelectSymbolAndTrade={(sym) => {
                setSelectedSymbol(sym);
                setNav("terminal");
              }}
            />
          )}

          {nav === "markets" && (
            <MarketsView
              instruments={instruments}
              ticks={ticks}
              onSelectSymbolAndTrade={(sym) => {
                setSelectedSymbol(sym);
                setNav("terminal");
              }}
            />
          )}

          {nav === "my_strategies" && (
            <MyStrategiesView
              onOpenBuilder={() => setNav("strategy_lab")}
              onOpenBacktest={() => setNav("backtest")}
            />
          )}

          {nav === "learn" && (
            <LearnView
              onRestartTour={() => setShowOnboarding(true)}
              onNavigate={(t) => setNav(t as NavTab)}
            />
          )}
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

        {nav === "strategy_lab" && (
          <StrategyLabView
            instruments={instruments}
            initialPrompt={prefillPrompt}
            isBeginner={isBeginner}
            onSendToBacktest={() => setNav("backtest")}
          />
        )}

        {nav === "backtest" && <BacktestCenterView instruments={instruments} isBeginner={isBeginner} />}

        {nav === "bots" && activeAccount && (
          <BotControlCenterView
            activeAccount={liveAccount || activeAccount}
            isBeginner={isBeginner}
            onSelectSymbolAndOpenChart={(sym) => {
              setSelectedSymbol(sym);
              setNav("terminal");
            }}
          />
        )}

        {nav === "copilot" && <ApexPilotCopilotView />}

        {nav === "marketplace" && <MarketplaceView />}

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
                { id: "strategy_lab" as const, label: "Strategy Lab", icon: Layers },
                { id: "backtest" as const, label: "Backtest", icon: FlaskConical },
                { id: "marketplace" as const, label: "Marketplace", icon: BookMarked },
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
                logout();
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
              setNav("bots");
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
