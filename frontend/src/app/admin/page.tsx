
// Admin dashboard: the 8 metric cards + per-agent workload table (§11).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import { AgentWorkload } from "@/lib/types";
import { MetricCard } from "@/components/MetricCard";
import { AgentWorkloadTable } from "@/components/AgentWorkloadTable";

interface Metrics {
  total_orders: number;
  pending_orders: number;
  active_orders: number;
  completed_orders: number;
  failed_orders: number;
  delayed_orders: number;
  available_agents: number;
  workload: AgentWorkload[];
}

export default function AdminDashboardPage() {
  const [m, setM] = useState<Metrics | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Metrics>("/admin/metrics").then(setM).catch((e) => setError(e.message));
  }, []);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!m) return <p className="text-sm text-gray-500">Loading metrics…</p>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Operations overview</h1>
        <div className="flex gap-3 text-sm">
          <Link href="/admin/orders" className="rounded-lg bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700">
            Orders
          </Link>
          <Link href="/admin/agents" className="rounded-lg border border-gray-300 bg-white px-4 py-2 font-medium hover:bg-gray-50">
            Agents & businesses
          </Link>
        </div>
      </div>

      {/* Metric cards — tone highlights problems */}
      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <MetricCard label="Total orders" value={m.total_orders} />
        <MetricCard label="Pending" value={m.pending_orders} tone="warning" />
        <MetricCard label="Active" value={m.active_orders} />
        <MetricCard label="Completed" value={m.completed_orders} tone="success" />
        <MetricCard label="Failed / cancelled" value={m.failed_orders} tone="danger" />
        <MetricCard label="Delayed" value={m.delayed_orders} tone={m.delayed_orders > 0 ? "danger" : "default"} />
        <MetricCard label="Agents online" value={m.available_agents} tone="success" />
        <MetricCard label="Agents total" value={m.workload.length} />
      </div>

      <div>
        <h2 className="mb-3 text-lg font-semibold">Agent workload</h2>
        <AgentWorkloadTable agents={m.workload} />
      </div>
    </div>
  );
}
