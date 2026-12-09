// Auth is cookie-based: this segment must never be statically prerendered
// (a prerendered 307 from a no-cookie request would be served to logged-in users).
export const dynamic = "force-dynamic";

// Agent dashboard shell (Phase 6/9 add availability toggle + order cards).
import { redirect } from "next/navigation";

import { DashboardShell } from "@/components/DashboardShell";
import { getSessionUser } from "@/lib/auth";

export default async function AgentLayout({ children }: { children: React.ReactNode }) {
  const user = await getSessionUser();
  if (!user || user.role !== "agent") redirect("/login");

  return <DashboardShell role="agent" userName={user.name}>{children}</DashboardShell>;
}
