const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws/stream";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("apexpaper_token");
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem("apexpaper_token", token);
  else localStorage.removeItem("apexpaper_token");
}

export function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken();
  const method = (options.method || "GET").toUpperCase();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCookie("apexpaper_csrf");
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const timeoutMs = path.includes("/backtest") ? 60000 : 25000;
  const maxAttempts = method === "GET" ? 2 : 1;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${API_URL}${path}`, {
        ...options,
        credentials: "include",
        headers,
        signal: controller.signal,
      });
      clearTimeout(timer);

      if (!res.ok) {
        if (attempt < maxAttempts && (res.status === 502 || res.status === 503)) {
          await new Promise((r) => setTimeout(r, 600));
          continue;
        }
        let msg = `Request failed (${res.status})`;
        try {
          const err = await res.json();
          if (typeof err.detail === "string") {
            msg = err.detail;
          } else if (Array.isArray(err.detail)) {
            msg = err.detail.map((e: any) => e.msg || JSON.stringify(e)).join("; ");
          } else if (err.detail && typeof err.detail === "object") {
            msg = err.detail.message || JSON.stringify(err.detail);
          }
        } catch {
          // ignore
        }
        throw new Error(msg);
      }
      return res.json();
    } catch (err: any) {
      clearTimeout(timer);
      if (attempt < maxAttempts && err?.name !== "AbortError") {
        await new Promise((r) => setTimeout(r, 600));
        continue;
      }
      if (err?.name === "AbortError") {
        throw new Error("Request timed out. Please retry.");
      }
      throw err;
    }
  }
  throw new Error("Request failed");
}

export const api = {
  // Auth
  demoLogin: () => request<{ access_token: string; user: any }>("/api/auth/demo", { method: "POST" }),
  logout: () => request<{ status: string }>("/api/auth/logout", { method: "POST" }),
  login: (username_or_email: string, password: string) =>
    request<{ access_token: string; user: any }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username_or_email, password }),
    }),
  register: (email: string, username: string, password: string, invite_code?: string) =>
    request<{ access_token: string; user: any }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, username, password, invite_code: invite_code || undefined }),
    }),
  me: () => request<any>("/api/auth/me"),
  deleteUser: () => request<any>("/api/auth/me", { method: "DELETE" }),

  // Market
  getInstruments: () => request<any[]>("/api/market/instruments"),
  getCandles: (symbol: string, timeframe: string, limit = 200) =>
    request<any[]>(`/api/market/candles/${symbol}?timeframe=${timeframe}&limit=${limit}`),
  getOrderFlow: (symbol: string, timeframe: string, step?: number, limit = 10) =>
    request<any>(
      `/api/market/orderflow/${symbol}?timeframe=${timeframe}&limit=${limit}${step ? `&step=${step}` : ""}`
    ),
  getMarketHealth: () => request<any>("/api/market/health"),

  // Accounts
  getAccounts: () => request<any[]>("/api/accounts"),
  createAccount: (body: any) =>
    request<any>("/api/accounts", { method: "POST", body: JSON.stringify(body) }),
  updateAccount: (accountId: string, body: any) =>
    request<any>(`/api/accounts/${accountId}`, { method: "PATCH", body: JSON.stringify(body) }),
  resetAccount: (accountId: string, starting_balance?: number) =>
    request<any>(`/api/accounts/${accountId}/reset`, {
      method: "POST",
      body: JSON.stringify({ starting_balance }),
    }),

  // Orders & Positions
  placeOrder: (body: any) =>
    request<any>("/api/orders", { method: "POST", body: JSON.stringify(body) }),
  getOrders: (accountId: string) => request<any[]>(`/api/orders?account_id=${accountId}`),
  cancelOrder: (orderId: string) => request<any>(`/api/orders/${orderId}`, { method: "DELETE" }),
  getPositions: (accountId: string) => request<any[]>(`/api/positions?account_id=${accountId}`),
  updatePositionRisk: (positionId: string, body: any) =>
    request<any>(`/api/positions/${positionId}/risk`, { method: "PATCH", body: JSON.stringify(body) }),
  closePosition: (positionId: string, quantity?: number) =>
    request<any>(`/api/positions/${positionId}/close`, {
      method: "POST",
      body: JSON.stringify(quantity ? { quantity } : {}),
    }),

  // Trades & Analytics
  getTrades: (accountId: string) => request<any[]>(`/api/trades?account_id=${accountId}`),
  updateTradeJournal: (tradeId: string, body: any) =>
    request<any>(`/api/trades/${tradeId}/journal`, { method: "PATCH", body: JSON.stringify(body) }),
  getAnalytics: (accountId: string) => request<any>(`/api/analytics/${accountId}`),
  getAdvancedAnalytics: (
    accountId: string,
    params?: { start_date?: string; end_date?: string; symbol?: string; strategy?: string }
  ) => {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set("start_date", params.start_date);
    if (params?.end_date) qs.set("end_date", params.end_date);
    if (params?.symbol) qs.set("symbol", params.symbol);
    if (params?.strategy) qs.set("strategy", params.strategy);
    const qStr = qs.toString();
    return request<any>(`/api/analytics/${accountId}/advanced${qStr ? `?${qStr}` : ""}`);
  },
  downloadAnalyticsCsv: (accountId: string) =>
    request<string>(`/api/analytics/${accountId}/export-csv`),

  // Simulator Config
  getConfig: () => request<any>("/api/config"),
  updateConfig: (body: any) =>
    request<any>("/api/config", { method: "PATCH", body: JSON.stringify(body) }),

  // ApexPilot AI
  getPrebuiltStrategies: () => request<any[]>("/api/apexpilot/prebuilt"),
  parseStrategyPrompt: (body: any) =>
    request<any>("/api/apexpilot/ai/parse", { method: "POST", body: JSON.stringify(body) }),
  getStrategies: () => request<any[]>("/api/apexpilot/strategies"),
  createStrategy: (body: any) =>
    request<any>("/api/apexpilot/strategies", { method: "POST", body: JSON.stringify(body) }),
  updateStrategy: (strategyId: string, body: any) =>
    request<any>(`/api/apexpilot/strategies/${strategyId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  getStrategyVersions: (strategyId: string) =>
    request<any[]>(`/api/apexpilot/strategies/${strategyId}/versions`),
  runBacktest: (body: any) =>
    request<any>("/api/apexpilot/backtest", { method: "POST", body: JSON.stringify(body) }),
  getBacktests: (strategyId?: string) =>
    request<any[]>(`/api/apexpilot/backtests${strategyId ? `?strategy_id=${strategyId}` : ""}`),
  getPairsCompatibility: (timeframe = "15m") =>
    request<any[]>(`/api/apexpilot/pairs/compatibility?timeframe=${timeframe}`),
  getBots: () => request<any[]>("/api/apexpilot/bots"),
  createBot: (body: any) =>
    request<any>("/api/apexpilot/bots", { method: "POST", body: JSON.stringify(body) }),
  updateBot: (botId: string, body: any) =>
    request<any>(`/api/apexpilot/bots/${botId}`, { method: "PATCH", body: JSON.stringify(body) }),
  botAction: (botId: string, action: string) =>
    request<any>(`/api/apexpilot/bots/${botId}/action`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  scanBot: (botId: string) =>
    request<any>(`/api/apexpilot/bots/${botId}/scan`, { method: "POST" }),
  getBotActivity: (botId: string) =>
    request<any>(`/api/apexpilot/bots/${botId}/activity`),
  getRiskDashboard: (accountId?: string) =>
    request<any>(`/api/apexpilot/risk/dashboard${accountId ? `?account_id=${accountId}` : ""}`),
  triggerPortfolioKillSwitch: (accountId?: string) =>
    request<any>(`/api/apexpilot/risk/kill-switch${accountId ? `?account_id=${accountId}` : ""}`, { method: "POST" }),
  resumeRiskAccount: (accountId: string) =>
    request<any>(`/api/apexpilot/risk/resume-account?account_id=${accountId}`, { method: "POST" }),
  deleteBot: (botId: string) =>
    request<any>(`/api/apexpilot/bots/${botId}`, { method: "DELETE" }),
  emergencyStopAll: () =>
    request<any>("/api/apexpilot/bots/emergency-stop-all", { method: "POST" }),
  askBotAssistant: (botId: string, question: string) =>
    request<any>(`/api/apexpilot/bots/${botId}/assistant`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  getCopilotHistory: () => request<{ messages: any[] }>("/api/apexpilot/copilot/history"),
  copilotChat: (payload: { question: string; bot_id?: string; account_id?: string }) =>
    request<any>("/api/apexpilot/copilot/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCopilotRecommendations: () => request<{ recommendations: any[] }>("/api/apexpilot/copilot/recommendations"),
  generateCopilotRecommendations: () =>
    request<{ generated_count: number; recommendations: any[] }>("/api/apexpilot/copilot/recommendations/generate", {
      method: "POST",
    }),
  respondCopilotRecommendation: (recId: string, action: "ACCEPT" | "REJECT") =>
    request<any>(`/api/apexpilot/copilot/recommendations/${recId}/respond`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  getBotSignals: (symbol?: string) =>
    request<any[]>(`/api/apexpilot/signals${symbol ? `?symbol=${symbol}` : ""}`),
  getBotNotifications: () => request<any[]>("/api/apexpilot/notifications"),
  markNotificationsRead: () =>
    request<any>("/api/apexpilot/notifications/read-all", { method: "POST" }),
  getApexPilotDashboard: (accountId?: string) =>
    request<any>(`/api/apexpilot/dashboard${accountId ? `?account_id=${accountId}` : ""}`),

  // Closed Beta: Analytics, Feedback, Access & Admin
  getBetaAccessStatus: () =>
    request<{ invite_only_enabled: boolean; max_beta_users: number; spots_remaining: number }>("/api/beta/access/status"),
  trackBetaEvent: (event_name: string, properties?: Record<string, any>, object_id?: string) =>
    request<any>("/api/beta/events", {
      method: "POST",
      body: JSON.stringify({ event_name, properties, object_id }),
    }).catch(() => {}),
  sendSessionHeartbeat: (body: { session_key: string; current_page: string; last_action: string; device: string }) =>
    request<any>("/api/beta/session/heartbeat", {
      method: "POST",
      body: JSON.stringify(body),
    }).catch(() => {}),
  submitBetaFeedback: (body: {
    category: "bug" | "feature" | "feedback" | "support";
    rating?: number;
    message: string;
    page?: string;
    device?: string;
    error_context?: string;
  }) => request<any>("/api/beta/feedback", { method: "POST", body: JSON.stringify(body) }),
  getBetaAdminDashboard: () => request<any>("/api/beta/admin/dashboard"),
  getBetaAdminAccess: () => request<any>("/api/beta/admin/access"),
  updateBetaAdminAccess: (body: { invite_only_enabled?: boolean; max_beta_users?: number }) =>
    request<any>("/api/beta/admin/access", { method: "PATCH", body: JSON.stringify(body) }),
  createBetaInvite: (body: { code?: string; email?: string; max_uses?: number }) =>
    request<any>("/api/beta/admin/invites", { method: "POST", body: JSON.stringify(body) }),
  revokeBetaInvite: (inviteId: string) =>
    request<any>(`/api/beta/admin/invites/${inviteId}`, { method: "DELETE" }),

  // Founder Control Center (Admin-Only)
  getFounderOverview: () => request<any>("/api/founder/overview"),
  getFounderLiveUsers: () => request<any[]>("/api/founder/users/live"),
  getFounderTimeline: (userId?: string) =>
    request<any[]>(`/api/founder/timeline${userId ? `?user_id=${userId}` : ""}`),
  getFounderUserDetail: (userId: string) => request<any>(`/api/founder/users/${userId}`),
  founderUpdateUserStatus: (userId: string, action: "approve" | "reject" | "suspend" | "reactivate", reason = "") =>
    request<any>(`/api/founder/users/${userId}/status`, {
      method: "POST",
      body: JSON.stringify({ action, reason }),
    }),
  getFounderSystemHealth: () => request<any>("/api/founder/system-health"),
  getFounderAuditLogs: () => request<any[]>("/api/founder/audit-logs"),

  // ApexPaper V2 — AI Strategy Architect, DSL v2.0 Validation & Approval
  architectStrategy: (payload: {
    prompt: string;
    strategy_name?: string;
    timeframe?: string;
    instruments?: string[];
    sl_pct?: number;
    tp_pct?: number;
    risk_per_trade_pct?: number;
  }) =>
    request<any>("/api/apexpilot/ai/architect", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  validateStrategy: (payload: { dsl?: any; config?: any; name?: string; instruments?: string[] }) =>
    request<any>("/api/apexpilot/strategies/validate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getStrategy: (strategyId: string) => request<any>(`/api/apexpilot/strategies/${strategyId}`),
  getCodeLabTemplates: () => request<{ templates: any[] }>("/api/apexpilot/code-lab/templates"),
  testCodeLab: (payload: { code: string; symbol: string; timeframe: string; bars?: number; indicators?: any }) =>
    request<any>("/api/apexpilot/code-lab/test", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  approveStrategy: (strategyId: string, note?: string) =>
    request<any>(`/api/apexpilot/strategies/${strategyId}/approve`, {
      method: "POST",
      body: JSON.stringify({ note: note || "Approved by user for backtesting" }),
    }),
  graphToDsl: (graph: any) =>
    request<any>("/api/apexpilot/strategies/graph-to-dsl", {
      method: "POST",
      body: JSON.stringify(graph),
    }),
  previewSignal: (payload: { strategy_id?: string; config?: any; symbol: string; timeframe?: string }) =>
    request<any>("/api/apexpilot/strategies/preview-signal", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getBacktestDetail: (id: string) => request<any>(`/api/apexpilot/backtests/${id}`),
  runBacktestMonteCarlo: (id: string, payload: { simulations: number; seed: number; ruin_drawdown_pct: number; method: string }) =>
    request<any>(`/api/apexpilot/backtests/${id}/monte-carlo`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  runBacktestSensitivity: (id: string, payload: { symbol?: string; sl_values: number[]; tp_values: number[] }) =>
    request<any>(`/api/apexpilot/backtests/${id}/sensitivity`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelBacktest: (id: string) =>
    request<any>(`/api/apexpilot/backtests/${id}/cancel`, { method: "POST" }),
  compareBacktests: (backtest_ids: string[]) =>
    request<any>("/api/apexpilot/backtests/compare", {
      method: "POST",
      body: JSON.stringify({ backtest_ids }),
    }),
  downloadBacktestCsv: async (id: string) => {
    const token = getToken();
    const res = await fetch(`${API_URL}/api/apexpilot/backtests/${id}/export-csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error("CSV export failed");
    return res.text();
  },
};
