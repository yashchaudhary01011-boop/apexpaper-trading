"use client";

import { useEffect, useState } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { User } from "@/types/trading";

export function useAuth() {
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState(false);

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

  const logout = () => {
    setToken(null);
    setUser(null);
  };

  return { user, setUser, authChecked, logout };
}
