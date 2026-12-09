// Auth is cookie-based: this segment must never be statically prerendered
// (a prerendered 307 from a no-cookie request would be served to logged-in users).
export const dynamic = "force-dynamic";

// Business dashboard shell (Phase 9 fills in nav + order table content).
import { redirect } from "next/navigation";

import { DashboardShell } from "@/components/DashboardShell";
import { getSessionUser } from "@/lib/auth";

export default async function BusinessLayout({ children }: { children: React.ReactNode }) {
  const user = await getSessionUser();
  if (!user || user.role !== "business") redirect("/login");

  return <DashboardShell role="business" userName={user.name}>{children}</DashboardShell>;
}
