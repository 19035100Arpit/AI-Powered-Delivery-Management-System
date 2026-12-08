import "server-only";

import { api } from "./api";
import type { User } from "./types";

/**
 * Server-side session read: asks the backend who the cookie belongs to.
 * Used by server components (layouts, /page.tsx redirect) — the cookie is
 * forwarded automatically because `api()` uses credentials: "include" and
 * server-side fetch of same-origin /api keeps the request cookies.
 * Returns null when not logged in or the session is invalid.
 */
export async function getSessionUser(): Promise<User | null> {
  try {
    return await api<User>("/auth/me");
  } catch {
    return null;
  }
}

/** Where each role lands after login. */
export function homeFor(role: User["role"]): string {
  switch (role) {
    case "admin":
      return "/admin";
    case "business":
      return "/business";
    case "agent":
      return "/agent";
  }
}
