import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, AUTH_EXPIRED_EVENT, getToken, setToken } from "../api/client";
import { clearImageCache } from "../components/AuthImage";
import type { AuthResponse, User } from "../api/types";

type Status = "loading" | "authed" | "anon" | "offline";

interface AuthContextValue {
  user: User | null;
  status: Status;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
  retry: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<Status>(getToken() ? "loading" : "anon");

  const loadSession = useCallback(() => {
    if (!getToken()) {
      setStatus("anon");
      return;
    }
    setStatus("loading");
    api
      .get<User>("/api/auth/me")
      .then((u) => {
        setUser(u);
        setStatus("authed");
      })
      .catch((err) => {
        if (err instanceof ApiError && err.status === 401) {
          setToken(null);
          setStatus("anon");
        } else {
          // Server down or erroring: keep the token, don't pretend they're signed out.
          setStatus("offline");
        }
      });
  }, []);

  useEffect(loadSession, [loadSession]);

  const endSession = useCallback(() => {
    setToken(null);
    setUser(null);
    clearImageCache();
    setStatus("anon");
  }, []);

  useEffect(() => {
    window.addEventListener(AUTH_EXPIRED_EVENT, endSession);
    return () => window.removeEventListener(AUTH_EXPIRED_EVENT, endSession);
  }, [endSession]);

  async function establish(res: AuthResponse) {
    clearImageCache(); // never show a previous account's cached photos
    setToken(res.access_token);
    setUser(res.user);
    setStatus("authed");
  }

  async function login(email: string, password: string) {
    await establish(await api.post<AuthResponse>("/api/auth/login", { email, password }));
  }

  async function register(email: string, password: string, fullName: string) {
    await establish(await api.post<AuthResponse>("/api/auth/register", { email, password, full_name: fullName }));
  }

  return (
    <AuthContext.Provider value={{ user, status, login, register, logout: endSession, retry: loadSession }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
