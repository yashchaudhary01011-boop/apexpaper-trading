"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, getToken, WS_URL } from "@/lib/api";
import { Instrument, MarketHealth, MarketTick, User } from "@/types/trading";

interface StreamCallbacks {
  onAccountUpdate?: (accountId: string) => void;
  onBotSignal?: (sig: any) => void;
  onBotNotification?: (notif: any) => void;
  onReconnect?: () => void;
}

const TICK_FLUSH_INTERVAL_MS = 100;
const PING_INTERVAL_MS = 5000;
const PONG_TIMEOUT_MS = 15000;
const BASE_BACKOFF_MS = 1000;
const MAX_BACKOFF_MS = 30000;

export function useMarketStream(user: User | null, callbacks: StreamCallbacks) {
  const [instruments, setInstruments] = useState<Instrument[]>([]);
  const [ticks, setTicks] = useState<Record<string, MarketTick>>({});
  const [health, setHealth] = useState<MarketHealth | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const cbRef = useRef(callbacks);
  cbRef.current = callbacks;

  const userId = user?.id ?? null;

  useEffect(() => {
    if (!userId) {
      setWsConnected(false);
      return;
    }

    let alive = true;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    let pingTimer: ReturnType<typeof setInterval> | undefined;
    let flushTimer: ReturnType<typeof setTimeout> | undefined;
    let hadConnectedOnce = false;
    let reconnectAttempts = 0;
    let lastServerActivityAt = Date.now();
    let pendingTicks: Record<string, MarketTick> = {};
    let latestTickMeta: MarketTick | null = null;

    const flushPendingTicks = () => {
      flushTimer = undefined;
      if (!alive) return;
      const batch = pendingTicks;
      const meta = latestTickMeta;
      const keys = Object.keys(batch);
      if (keys.length === 0) return;
      pendingTicks = {};
      latestTickMeta = null;

      setTicks((prev) => {
        let changed = false;
        const next = { ...prev };
        for (const sym of keys) {
          const incoming = batch[sym];
          const existing = prev[sym];
          if (!existing || incoming.timestamp_ms >= existing.timestamp_ms) {
            next[sym] = incoming;
            changed = true;
          }
        }
        return changed ? next : prev;
      });

      if (meta) {
        setHealth((prev) =>
          prev
            ? {
                ...prev,
                connected: true,
                provider_name: meta.provider,
                is_live_market_data: meta.is_live,
                last_tick_ms: meta.timestamp_ms,
              }
            : prev
        );
      }
    };

    const scheduleFlush = () => {
      if (!flushTimer) {
        flushTimer = setTimeout(flushPendingTicks, TICK_FLUSH_INTERVAL_MS);
      }
    };

    const clearTimers = () => {
      clearTimeout(reconnectTimer);
      clearInterval(pingTimer);
      clearTimeout(flushTimer);
      flushTimer = undefined;
    };

    const connect = () => {
      if (!alive) return;
      const token = getToken();
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!alive) {
          ws.close();
          return;
        }
        if (token && ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "auth", token }));
        }
        reconnectAttempts = 0;
        lastServerActivityAt = Date.now();
        setWsConnected(true);
        if (hadConnectedOnce) {
          cbRef.current.onReconnect?.();
        }
        hadConnectedOnce = true;

        clearInterval(pingTimer);
        pingTimer = setInterval(() => {
          if (!alive || ws !== wsRef.current) return;
          if (Date.now() - lastServerActivityAt > PONG_TIMEOUT_MS) {
            try {
              ws.close(4000, "heartbeat_timeout");
            } catch {
              // ignore
            }
            return;
          }
          if (ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, PING_INTERVAL_MS);
      };

      ws.onmessage = (ev) => {
        if (!alive) return;
        lastServerActivityAt = Date.now();
        try {
          const msg = JSON.parse(ev.data);
          if (!msg || typeof msg !== "object" || typeof msg.type !== "string") return;

          if (msg.type === "snapshot" && msg.data && typeof msg.data === "object") {
            if (msg.data.health) setHealth(msg.data.health);
            if (msg.data.ticks && typeof msg.data.ticks === "object") {
              setTicks((prev) => ({ ...prev, ...msg.data.ticks }));
            }
          } else if (msg.type === "tick" && msg.data && typeof msg.data === "object") {
            const t = msg.data as MarketTick;
            if (typeof t.symbol !== "string" || typeof t.price !== "number") return;
            const queued = pendingTicks[t.symbol];
            if (!queued || t.timestamp_ms >= queued.timestamp_ms) {
              pendingTicks[t.symbol] = t;
              latestTickMeta = t;
              scheduleFlush();
            }
          } else if (msg.type === "pong" && msg.data?.health) {
            setHealth(msg.data.health);
          } else if (msg.type === "account_update" && typeof msg.data?.account_id === "string") {
            cbRef.current.onAccountUpdate?.(msg.data.account_id);
          } else if (msg.type === "bot_signal" && msg.data) {
            cbRef.current.onBotSignal?.(msg.data);
          } else if (msg.type === "bot_notification" && msg.data) {
            cbRef.current.onBotNotification?.(msg.data);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onerror = () => {
        if (!alive) return;
        if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
          try {
            ws.close();
          } catch {
            // ignore
          }
        }
      };

      ws.onclose = () => {
        clearInterval(pingTimer);
        if (!alive) return;
        setWsConnected(false);
        setHealth((prev) => (prev ? { ...prev, connected: false } : prev));
        const expDelay = Math.min(MAX_BACKOFF_MS, BASE_BACKOFF_MS * Math.pow(2, reconnectAttempts));
        const jitter = Math.floor(Math.random() * 400);
        reconnectAttempts += 1;
        reconnectTimer = setTimeout(connect, expDelay + jitter);
      };
    };

    connect();
    return () => {
      alive = false;
      clearTimers();
      const ws = wsRef.current;
      wsRef.current = null;
      if (ws) {
        ws.onopen = null;
        ws.onmessage = null;
        ws.onerror = null;
        ws.onclose = null;
        try {
          ws.close();
        } catch {
          // ignore
        }
      }
    };
  }, [userId]);

  const initMarketSnapshot = useCallback(async () => {
    const [insts, h] = await Promise.all([api.getInstruments(), api.getMarketHealth()]);
    setInstruments(insts);
    const initTicks: Record<string, MarketTick> = {};
    for (const i of insts) {
      if (i.tick) initTicks[i.symbol] = i.tick;
    }
    setTicks((prev) => ({ ...initTicks, ...prev }));
    setHealth(h);
    return insts;
  }, []);

  return { instruments, ticks, health, wsConnected, initMarketSnapshot };
}
