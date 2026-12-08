// Shared role→home mapping (used by login page and middleware keeps its own
// edge-safe copy; this one is for client/server components).
export function homeFor(role: string): string {
  switch (role) {
    case "admin":
      return "/admin";
    case "business":
      return "/business";
    case "agent":
      return "/agent";
    default:
      return "/login";
  }
}
