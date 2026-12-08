// Auth is cookie-based: this segment must never be statically prerendered
// (a prerendered 307 from a no-cookie request would be served to logged-in users).
export const dynamic = "force-dynamic";

// Business dashboard shell (Phase 9 fills in nav + order table content).
import { redirect } from "next/navigation";

import { getSessionUser } from "@/lib/auth";

export default async function BusinessLayout({ children }: { children: React.ReactNode }) {
  const user = await getSessionUser();
  if (!user || user.role !== "business") redirect("/login");

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="bg-white border-b px-6 py-3 flex items-center justify-between">
        <span className="font-semibold">Delivery Management — Business</span>
        <span className="text-sm text-slate-500">{user.name}</span>
      </header>
      <main className="p-6">{children}</main>
    </div>
  );
}
