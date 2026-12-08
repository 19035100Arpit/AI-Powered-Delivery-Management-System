import "server-only";

import type { User } from "./types";

/**
 * Server-side session read: asks the backend who the cookie belongs to.
 * This runs in server components, where fetch() needs an ABSOLUTE URL
 * (relative /api only works in the browser). We call the backend directly
 * with BACKEND_URL and forward the incoming request's session cookie.
 * Returns null when not logged in or the session is invalid.
 */
export async function getSessionUser(): Promise<User | null> {
  try {
    // Pull the session cookie out of the CURRENT server-side request.
    const { cookies } = await import("next/headers");
    const cookieStore = await cookies();
    const token = cookieStore.get("dms_session")?.value;

    const backendUrl =
      process.env.BACKEND_URL ?? "http://localhost:8000";
    const res = await fetch(`${backendUrl}/auth/me`, {
      headers: token ? { Cookie: `dms_session=${token}` } : {},
      cache: "no-store", // session state must never be cached
    });
    if (!res.ok) return null;
    return (await res.json()) as User;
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
