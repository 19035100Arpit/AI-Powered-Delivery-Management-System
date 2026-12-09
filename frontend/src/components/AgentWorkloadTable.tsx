// Admin workload table: every agent, active/max_active with a progress bar.
"use client";

import { AgentWorkload } from "@/lib/types";
import { FeedbackState } from "@/components/FeedbackState";

export function AgentWorkloadTable({ agents }: { agents: AgentWorkload[] }) {
  if (agents.length === 0) {
    return (
      <FeedbackState
        kind="empty"
        title="No agents yet"
        description="Agent workload will appear here when an agent account is available."
      />
    );
  }
  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
        <thead className="border-b border-slate-100 bg-slate-50/80 text-left text-[10px] font-semibold uppercase tracking-[0.13em] text-slate-400">
          <tr>
            <th className="px-5 py-3.5 font-semibold">Agent</th>
            <th className="px-5 py-3.5 font-semibold">Availability</th>
            <th className="px-5 py-3.5 font-semibold">Active orders</th>
            <th className="w-56 px-5 py-3.5 font-semibold">Capacity</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {agents.map((a) => (
            <tr key={a.agent_id} className="transition-colors hover:bg-slate-50/70">
              <td className="px-5 py-4">
                <p className="font-medium text-slate-800">{a.name}</p>
                <p className="mt-0.5 text-xs text-slate-500">{a.email}</p>
              </td>
              <td className="px-5 py-4">
                <span
                  className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${
                    a.is_available
                      ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/15"
                      : "bg-slate-100 text-slate-500 ring-1 ring-slate-500/10"
                  }`}
                >
                  <span className={`mr-1.5 mt-1 h-1.5 w-1.5 rounded-full ${a.is_available ? "bg-emerald-500" : "bg-slate-400"}`} />
                  {a.is_available ? "Available" : "Offline"}
                </span>
              </td>
              <td className="px-5 py-4 font-medium tabular-nums text-slate-700">
                {a.active_orders} / {a.max_active}
              </td>
              <td className="px-5 py-4">
                <div className="h-1.5 w-full rounded-full bg-slate-100">
                  <div
                    className={`h-1.5 rounded-full transition-all ${
                      a.active_orders >= a.max_active ? "bg-rose-500" : "bg-orange-500"
                    }`}
                    style={{
                      width: `${a.max_active > 0 ? Math.min(100, (a.active_orders / a.max_active) * 100) : 0}%`,
                    }}
                  />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
        </table>
      </div>
    </div>
  );
}
