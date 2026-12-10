
// Admin dashboard: the 8 metric cards + per-agent workload table (§11).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/api";
import type { AgentWorkload } from "@/lib/types";
import { MetricCard } from "@/components/MetricCard";
import { AgentWorkloadTable } from "@/components/AgentWorkloadTable";
import { FeedbackState } from "@/components/FeedbackState";
import { Icon } from "@/components/Icon";
import { PageHeading } from "@/components/PageHeading";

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
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    apiGet<Metrics>("/admin/metrics")
      .then((metrics) => {
        if (active) setM(metrics);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Could not load operations metrics.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <FeedbackState
        kind="loading"
        title="Loading operations"
        description="Fetching the latest order and agent metrics."
      />
    );
  }
  if (error || !m) {
    return (
      <FeedbackState
        kind="error"
        title="Metrics are unavailable"
        description={error ?? "The metrics response was empty."}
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

  const atCapacity = m.workload.filter((agent) => agent.active_orders >= agent.max_active).length;

  return (
    <div className="space-y-7">
      <PageHeading
        eyebrow="Delivery operations"
        title="Operations overview"
        description="A live snapshot of orders in progress and the team handling them."
        action={
          <>
            <Link
              href="/admin/agents"
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 shadow-sm transition hover:border-slate-300 hover:bg-slate-50"
            >
              Team directory
            </Link>
            <Link
              href="/admin/orders"
              className="inline-flex items-center gap-2 rounded-xl bg-orange-500 px-4 py-2.5 text-xs font-semibold text-white shadow-sm shadow-orange-200 transition hover:bg-orange-600"
            >
              View orders <Icon name="arrow-right" size={15} />
            </Link>
          </>
        }
      />

      <section aria-label="Order and agent metrics" className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <MetricCard label="Total orders" value={m.total_orders} href="/admin/orders" icon="orders" />
        <MetricCard label="Pending orders" value={m.pending_orders} href="/admin/orders?status=PENDING" tone="warning" icon="clock" />
        <MetricCard label="Active orders" value={m.active_orders} href="/admin/orders?status=ACTIVE" tone="default" icon="truck" />
        <MetricCard label="Completed orders" value={m.completed_orders} href="/admin/orders?status=DELIVERED" tone="success" icon="check" />
        <MetricCard label="Failed / cancelled" value={m.failed_orders} href="/admin/orders?status=FAILED_CANCELLED" tone="danger" icon="alert" />
        <MetricCard label="Delayed orders" value={m.delayed_orders} href="/admin/orders?delayed=true" tone={m.delayed_orders > 0 ? "danger" : "success"} icon="clock" />
        <MetricCard label="Available agents" value={m.available_agents} href="/admin/agents?available=true" tone="success" icon="agents" />
        <MetricCard label="Total agents" value={m.workload.length} href="/admin/agents" icon="agents" />
      </section>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <section>
          <div className="mb-3 flex items-end justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Agent workload</h2>
              <p className="mt-1 text-xs text-slate-500">Availability and active delivery capacity</p>
            </div>
            <Link href="/admin/agents" className="text-xs font-semibold text-orange-700 hover:text-orange-800">
              View team <span aria-hidden="true">→</span>
            </Link>
          </div>
          <AgentWorkloadTable agents={m.workload} />
        </section>

        <aside className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-50 text-orange-600">
              <Icon name="overview" size={17} />
            </span>
            <h2 className="text-sm font-semibold text-slate-900">Operations pulse</h2>
          </div>
          <div className="mt-5 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <span className="text-xs text-slate-500">Agents at capacity</span>
              <span className="text-sm font-semibold tabular-nums text-slate-800">{atCapacity}</span>
            </div>
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <span className="text-xs text-slate-500">Available team</span>
              <span className="text-sm font-semibold tabular-nums text-slate-800">
                {m.available_agents} / {m.workload.length}
              </span>
            </div>
            <div className="rounded-xl bg-slate-50 p-3.5">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Delayed deliveries</p>
              <p className="mt-1.5 text-sm font-medium text-slate-800">
                {m.delayed_orders === 0
                  ? "No active orders are currently flagged as delayed."
                  : `${m.delayed_orders} active ${m.delayed_orders === 1 ? "order needs" : "orders need"} attention.`}
              </p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
