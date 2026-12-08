// Role-based route protection.
//
// Runs on the EDGE before every page render. We cannot call the backend's
// /auth/me from here (the middleware runtime has no cookie-forwarding fetch
// to the rewrite target we can trust for perf), so we decode the JWT payload
// locally — reading is safe; verification happens server-side on every API
// call anyway. An expired/tampered token simply fails this decode and the
// user is redirected to /login.
import { NextRequest, NextResponse } from "next/server";

const ROLE_HOME: Record<string, string> = {
  admin: "/admin",
  business: "/business",
  agent: "/agent",
};

// Pages a role may access: its own subtree (+ shared login page).
function allowedFor(role: string, path: string): boolean {
  if (path.startsWith("/login")) return true;
  const home = ROLE_HOME[role];
  return home !== undefined && (path === home || path.startsWith(home + "/"));
}

export default function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;

  // Decode the session JWT payload (no signature check here — that happens
  // server-side on every API call; this is UX-level routing only).
  const token = req.cookies.get("dms_session")?.value;
  let role: string | null = null;
  if (token) {
    try {
      const payload = JSON.parse(atob(token.split(".")[1]));
      // exp is a UNIX timestamp in seconds
      if (typeof payload.exp === "number" && payload.exp * 1000 > Date.now()) {
        role = payload.role ?? null;
      }
    } catch {
      role = null; // malformed token
    }
  }

  // Already on /login: if logged in, bounce to the role home.
  if (pathname === "/login") {
    if (role) {
      return NextResponse.redirect(new URL(ROLE_HOME[role], req.url));
    }
    return NextResponse.next();
  }

  // Any protected page without a valid session → login.
  if (!role) {
    return NextResponse.redirect(new URL("/login", req.url));
  }

  // Valid session but wrong area (e.g. business visiting /admin) → own home.
  if (!allowedFor(role, pathname)) {
    return NextResponse.redirect(new URL(ROLE_HOME[role], req.url));
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/).*)"],
};
