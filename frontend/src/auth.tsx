import { createContext, createElement, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { MeResponse } from "./types";
import { api } from "./api";

interface AuthState {
  me: MeResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  login: (login: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    try {
      const data = await api.me();
      setMe(data);
      setError(null);
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      me,
      loading,
      error,
      refresh,
      login: async (loginValue, password) => {
        setError(null);
        await api.login(loginValue, password);
        await refresh();
      },
      logout: async () => {
        await api.logout();
        setMe(null);
      },
    }),
    [me, loading, error],
  );

  return createElement(AuthContext.Provider, { value }, children);
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("AuthProvider missing");
  return ctx;
}
