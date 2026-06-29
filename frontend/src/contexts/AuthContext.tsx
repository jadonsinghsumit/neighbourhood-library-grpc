"use client";
import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { logger } from '../lib/logger';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000/api/v1";

export type UserRole = "admin" | "staff";

export interface AuthUser {
  username: string;
  role: UserRole;
  token: string;
}

interface AuthContextType {
  user: AuthUser | null;
  login: (username: string, password: string, role: string) => Promise<void>;
  logout: () => void;
  authHeaders: () => Record<string, string>;
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>;
}

const AuthContext = createContext<AuthContextType | null>(null);
const STORAGE_KEY = "library_auth";
const ADMIN_IDLE_MS = 3 * 60 * 1000;

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);

  // On mount: if page was reloaded → clear session (force re-login). Otherwise restore from sessionStorage.
  useEffect(() => {
    const nav = (performance.getEntriesByType("navigation") as PerformanceNavigationTiming[])[0];
    if (nav?.type === "reload") {
      logger.info("[Auth] Page reload detected — session cleared, login required");
      sessionStorage.removeItem(STORAGE_KEY);
      return;
    }
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        setUser(parsed);
        logger.info(`[Auth] Session restored from sessionStorage — user='${parsed.username}' role='${parsed.role}'`);
      } else {
        logger.debug("[Auth] No session in sessionStorage — showing login screen");
      }
    } catch (err) {
      logger.warn("[Auth] Failed to parse sessionStorage session — clearing");
      sessionStorage.removeItem(STORAGE_KEY);
    }
  }, []);

  // Admin inactivity lock: auto-logout after 3 minutes of no interaction
  useEffect(() => {
    if (!user || user.role !== "admin") return;
    logger.debug(`[Auth] Admin inactivity timer armed for '${user.username}' (${ADMIN_IDLE_MS / 1000}s)`);
    let timer: ReturnType<typeof setTimeout>;
    const reset = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        logger.warn(`[Auth] ADMIN AUTO-LOCKED — '${user.username}' idle for ${ADMIN_IDLE_MS / 60000} min`);
        setUser(null);
        sessionStorage.removeItem(STORAGE_KEY);
      }, ADMIN_IDLE_MS);
    };
    const events = ["mousemove", "keydown", "mousedown", "scroll", "touchstart"];
    events.forEach(e => window.addEventListener(e, reset, { passive: true }));
    reset();
    return () => {
      clearTimeout(timer);
      events.forEach(e => window.removeEventListener(e, reset));
    };
  }, [user]);

  const login = useCallback(async (username: string, password: string, role: string) => {
    logger.info(`[Auth] Login attempt — username='${username}' role='${role}'`);
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, role }),
    });
    if (!res.ok) {
      const err = await res.json();
      logger.warn(`[Auth] LOGIN FAILED — username='${username}' role='${role}' reason='${err.detail || "unknown"}'`);
      throw new Error(err.detail || "Login failed");
    }
    const data = await res.json();
    const authUser: AuthUser = { username: data.username, role: data.role, token: data.access_token };
    setUser(authUser);
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(authUser));
    logger.info(`[Auth] LOGIN SUCCESS — username='${data.username}' role='${data.role}'`);
  }, []);

  const logout = useCallback(() => {
    logger.info(`[Auth] LOGOUT — user='${user?.username}'`);
    setUser(null);
    sessionStorage.removeItem(STORAGE_KEY);
  }, [user]);

  const authHeaders = useCallback((): Record<string, string> => {
    if (!user) return {};
    return { Authorization: `Bearer ${user.token}` };
  }, [user]);

  const apiFetch = useCallback(
    (path: string, init: RequestInit = {}): Promise<Response> => {
      const headers: Record<string, string> = {
        "Content-Type": "application/json",
        ...authHeaders(),
        ...(init.headers as Record<string, string> | undefined),
      };
      return fetch(`${API_BASE}${path}`, { ...init, headers });
    },
    [authHeaders]
  );

  return (
    <AuthContext.Provider value={{ user, login, logout, authHeaders, apiFetch }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
