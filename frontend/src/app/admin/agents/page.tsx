
// Admin: agents (workload + availability) and businesses lists (§8/§11).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { apiGet } from "@/lib/api";
import { AgentWorkloadTable } from "@/components/AgentWorkloadTable";
import type { AgentWorkload } from "@/lib/types";
import { FeedbackState } from "@/components/FeedbackState";
import { Icon } from "@/components/Icon";
import { PageHeading } from "@/components/PageHeading";

interface Business {
  id: number;
  email: string;
  name: string;
  role: string;
}

export default function AdminAgentsPage() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsText = searchParams.toString();
  const availableOnly = searchParams.get("available") === "true";
  const [agents, setAgents] = useState<AgentWorkload[] | null>(null);
  const [businesses, setBusinesses] = useState<Business[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiGet<AgentWorkload[]>(availableOnly ? "/admin/agents?available=true" : "/admin/agents"),
      apiGet<Business[]>("/admin/businesses"),
    ])
      .then(([a, b]) => { setAgents(a); setBusinesses(b); })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, [availableOnly]);

  function setAvailabilityFilter(value: string) {
    const params = new URLSearchParams(searchParamsText);
    if (value === "available") params.set("available", "true");
    else params.delete("available");
    const nextSearch = params.toString();
    router.replace(`${pathname}${nextSearch ? `?${nextSearch}` : ""}`, { scroll: false });
  }

  if (error) {
    return (
      <FeedbackState
        kind="error"
        title="Team directory unavailable"
        description={error}
        action={
          <button
            onClick={() => window.location.reload()}
            className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-700"
          >
            Try again
          </button>
        }
      />
    );
  }
  if (!agents || !businesses) {
    return (
      <FeedbackState
        kind="loading"
        title="Loading team directory"
        description="Fetching agent workload and business accounts."
      />
    );
  }

  return (
    <div className="space-y-7">
      <PageHeading
        eyebrow="People & capacity"
        title="Agents & businesses"
        description="Review agent availability, delivery capacity, and registered business accounts."
      />

      <section>
        <div className="mb-3 flex items-end justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Delivery agents</h2>
            <p className="mt-1 text-xs text-slate-500">{agents.length} agent{agents.length === 1 ? "" : "s"} in the directory</p>
          </div>
          <div className="flex items-center gap-3">
            <label>
              <span className="sr-only">Filter agents by availability</span>
              <select
                value={availableOnly ? "available" : "all"}
                onChange={(event) => setAvailabilityFilter(event.target.value)}
                className="h-9 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 outline-none transition focus:border-orange-400 focus:ring-4 focus:ring-orange-100"
              >
                <option value="all">All agents</option>
                <option value="available">Available only</option>
              </select>
            </label>
            <span className="rounded-full bg-orange-50 px-3 py-1 text-[11px] font-semibold text-orange-700">
              {agents.filter((agent) => agent.is_available).length} available
            </span>
          </div>
        </div>
        <AgentWorkloadTable agents={agents} />
      </section>

      <section className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Business accounts</h2>
            <p className="mt-1 text-xs text-slate-500">Businesses registered in the delivery system</p>
          </div>
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-50 text-slate-500">
            <Icon name="agents" size={18} />
          </span>
        </div>
        {businesses.length === 0 ? (
          <div className="px-5 py-8 text-center text-sm text-slate-500">No business accounts found.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
            <thead className="bg-slate-50/80 text-left text-[10px] font-semibold uppercase tracking-[0.13em] text-slate-400">
              <tr>
                <th className="px-5 py-3.5 font-semibold">Account</th>
                <th className="px-5 py-3.5 font-semibold">Business name</th>
                <th className="px-5 py-3.5 font-semibold">Email address</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {businesses.map((b) => (
                <tr key={b.id} className="transition-colors hover:bg-slate-50/70">
                  <td className="px-5 py-4 font-mono text-xs text-slate-500">#{b.id}</td>
                  <td className="px-5 py-4 font-medium text-slate-800">{b.name}</td>
                  <td className="px-5 py-4 text-slate-500">{b.email}</td>
                </tr>
              ))}
            </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
