"use client";
/**
 * Structured frontend logger.
 *
 * - Writes to browser console at the appropriate level (debug/info/warn/error).
 * - Fires-and-forgets a POST to /api/v1/logs/frontend so all frontend events
 *   land in the same backend log files alongside server-side messages.
 * - In dev mode (NODE_ENV !== "production") DEBUG messages also appear in the
 *   console; in production they are still shipped to the backend but suppressed
 *   in the browser to reduce noise.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000/api/v1";
const IS_PROD = process.env.NODE_ENV === "production";

type Level = "debug" | "info" | "warn" | "error" | "critical";

function timestamp(): string {
  return new Date().toISOString();
}

function ship(level: Level, message: string): void {
  // Fire-and-forget — never block the UI on log delivery
  fetch(`${API_BASE}/logs/frontend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ level, message: `[${timestamp()}] ${message}` }),
  }).catch(() => {
    // Silently swallow delivery errors — backend might be down, that's fine
  });
}

export const logger = {
  debug(message: string): void {
    if (!IS_PROD) console.debug(`[DEBUG] ${message}`);
    ship("debug", message);
  },

  info(message: string): void {
    console.info(`[INFO] ${message}`);
    ship("info", message);
  },

  warn(message: string): void {
    console.warn(`[WARN] ${message}`);
    ship("warn", message);
  },

  error(message: string, err?: unknown): void {
    const detail = err instanceof Error ? ` — ${err.message}` : err ? ` — ${String(err)}` : "";
    console.error(`[ERROR] ${message}${detail}`);
    ship("error", `${message}${detail}`);
  },

  critical(message: string, err?: unknown): void {
    const detail = err instanceof Error ? ` — ${err.message}` : err ? ` — ${String(err)}` : "";
    console.error(`[CRITICAL] ${message}${detail}`);
    ship("critical", `${message}${detail}`);
  },
};
