// Auth is cookie-based: this segment must never be statically prerendered
// (a prerendered 307 from a no-cookie request would be served to logged-in users).
export const dynamic = "force-dynamic";

import { redirect } from "next/navigation";

import { getSessionUser } from "@/lib/auth";
import { DashboardShell } from "@/components/DashboardShell";

export default async function AdminLayout({ children }: { children: React.ReactNode }) {
  const user = await getSessionUser();
  if (!user || user.role !== "admin") redirect("/login");

  return <DashboardShell role="admin" userName={user.name}>{children}</DashboardShell>;
}
