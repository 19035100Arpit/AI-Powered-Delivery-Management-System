// Role-based route protection. Dashboard layouts also validate the signed
// session with the backend before rendering protected content.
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

function isProtectedPath(path: string): boolean {
  return Object.values(ROLE_HOME).some(
    (home) => path === home || path.startsWith(home + "/"),
  );
}

function noStore(response: NextResponse): NextResponse {
  response.headers.set("Cache-Control", "private, no-store, max-age=0, must-revalidate");
  response.headers.set("Pragma", "no-cache");
  return response;
}

export default function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;

  // Decode the JWT payload for routing only. The protected layouts verify it
  // with the backend before rendering any dashboard content.
  const token = req.cookies.get("dms_session")?.value;
  let role: string | null = null;
  if (token) {
    try {
      const payload = JSON.parse(atob(token.split(".")[1]));
      // exp is a UNIX timestamp in seconds
      if (typeof payload.exp === "number" && payload.exp * 1000 > Date.now()) {
        role = typeof payload.role === "string" &&
          Object.prototype.hasOwnProperty.call(ROLE_HOME, payload.role)
          ? payload.role
          : null;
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

  if (!isProtectedPath(pathname)) return NextResponse.next();

  // Any protected page without a valid session -> login.
  if (!role) return noStore(NextResponse.redirect(new URL("/login", req.url)));

  // A valid session in the wrong area (e.g. business visiting /admin) -> own home.
  if (!allowedFor(role, pathname)) {
    return noStore(NextResponse.redirect(new URL(ROLE_HOME[role], req.url)));
  }

  return noStore(NextResponse.next());
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|api/).*)"],
};
