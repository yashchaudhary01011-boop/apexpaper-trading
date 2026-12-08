"use client";

import { useCallback, useState } from "react";
import { api } from "@/lib/api";

export function useBotEvents() {
  const [botSignals, setBotSignals] = useState<any[]>([]);
  const [notifications, setNotifications] = useState<any[]>([]);
  const [toast, setToast] = useState<{ title: string; message: string } | null>(null);

  const pushSignal = useCallback((sig: any) => {
    setBotSignals((prev) => [sig, ...prev].slice(0, 100));
  }, []);

  const pushNotification = useCallback((notif: any) => {
    setNotifications((prev) =>
      prev.some((n) => n.id === notif.id) ? prev : [notif, ...prev].slice(0, 50)
    );
    setToast({ title: notif.title, message: notif.message });
    setTimeout(() => setToast(null), 5000);
  }, []);

  const refreshBotEvents = useCallback(async () => {
    const [sigs, notifs] = await Promise.all([
      api.getBotSignals().catch(() => []),
      api.getBotNotifications().catch(() => []),
    ]);
    setBotSignals(sigs);
    setNotifications(notifs);
  }, []);

  const markAllRead = useCallback(async () => {
    await api.markNotificationsRead();
    setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
  }, []);

  return {
    botSignals,
    setBotSignals,
    notifications,
    setNotifications,
    toast,
    setToast,
    pushSignal,
    pushNotification,
    refreshBotEvents,
    markAllRead,
  };
}
