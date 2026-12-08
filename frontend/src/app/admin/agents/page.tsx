
// Admin: agents (workload + availability) and businesses lists (§8/§11).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useEffect, useState } from "react";
import { apiGet } from "@/lib/api";
import { AgentWorkloadTable } from "@/components/AgentWorkloadTable";
import { AgentWorkload } from "@/lib/types";

interface Business {
  id: number;
  email: string;
  name: string;
  role: string;
}

export default function AdminAgentsPage() {
  const [agents, setAgents] = useState<AgentWorkload[] | null>(null);
  const [businesses, setBusinesses] = useState<Business[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      apiGet<AgentWorkload[]>("/admin/agents"),
      apiGet<Business[]>("/admin/businesses"),
    ])
      .then(([a, b]) => { setAgents(a); setBusinesses(b); })
      .catch((e) => setError(e instanceof Error ? e.message : "Failed to load"));
  }, []);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!agents || !businesses) return <p className="text-sm text-gray-500">Loading…</p>;

  return (
    <div className="space-y-8">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Agents & businesses</h1>
        <a href="/admin" className="text-sm text-blue-600 hover:underline">← Dashboard</a>
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Agents ({agents.length})</h2>
        <AgentWorkloadTable agents={agents} />
      </section>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Businesses ({businesses.length})</h2>
        <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white shadow-sm">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 text-left text-gray-500">
              <tr>
                <th className="px-4 py-2 font-medium">#</th>
                <th className="px-4 py-2 font-medium">Name</th>
                <th className="px-4 py-2 font-medium">Email</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {businesses.map((b) => (
                <tr key={b.id}>
                  <td className="px-4 py-2 font-mono text-xs">{b.id}</td>
                  <td className="px-4 py-2 font-medium">{b.name}</td>
                  <td className="px-4 py-2 text-gray-600">{b.email}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
