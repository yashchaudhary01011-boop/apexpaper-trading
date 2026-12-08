"use client";

import { useEffect, useRef, useState } from "react";
import { api, getToken, WS_URL } from "@/lib/api";
import { Instrument, MarketHealth, MarketTick, User } from "@/types/trading";

interface StreamCallbacks {
  onAccountUpdate?: (accountId: string) => void;
  onBotSignal?: (sig: any) => void;
  onBotNotification?: (notif: any) => void;
  onReconnect?: () => void;
}

export function useMarketStream(user: User | null, callbacks: StreamCallbacks) {
  const [instruments, setInstruments] = useState<Instrument[]>([]);
  const [ticks, setTicks] = useState<Record<string, MarketTick>>({});
  const [health, setHealth] = useState<MarketHealth | null>(null);
  const [wsConnected, setWsConnected] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const cbRef = useRef(callbacks);
  cbRef.current = callbacks;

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
          cbRef.current.onReconnect?.();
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
            cbRef.current.onAccountUpdate?.(msg.data.account_id);
          } else if (msg.type === "bot_signal") {
            cbRef.current.onBotSignal?.(msg.data);
          } else if (msg.type === "bot_notification") {
            cbRef.current.onBotNotification?.(msg.data);
          }
        } catch {
          // ignore malformed frames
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
  }, [user]);

  const initMarketSnapshot = async () => {
    const [insts, h] = await Promise.all([api.getInstruments(), api.getMarketHealth()]);
    setInstruments(insts);
    const initTicks: Record<string, MarketTick> = {};
    for (const i of insts) {
      if (i.tick) initTicks[i.symbol] = i.tick;
    }
    setTicks((prev) => ({ ...initTicks, ...prev }));
    setHealth(h);
    return insts;
  };

  return { instruments, ticks, health, wsConnected, initMarketSnapshot };
}
