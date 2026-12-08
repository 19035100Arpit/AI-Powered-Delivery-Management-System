// Auth is cookie-based: this segment must never be statically prerendered
// (a prerendered 307 from a no-cookie request would be served to logged-in users).
export const dynamic = "force-dynamic";

// Agent dashboard shell (Phase 6/9 add availability toggle + order cards).
import { redirect } from "next/navigation";

import { getSessionUser } from "@/lib/auth";

export default async function AgentLayout({ children }: { children: React.ReactNode }) {
  const user = await getSessionUser();
  if (!user || user.role !== "agent") redirect("/login");

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-white border-b px-6 py-3 flex items-center justify-between">
        <span className="font-semibold">Delivery Management — Agent</span>
        <span className="text-sm text-slate-500">{user.name}</span>
      </header>
      <main className="p-6">{children}</main>
    </div>
  );
}
