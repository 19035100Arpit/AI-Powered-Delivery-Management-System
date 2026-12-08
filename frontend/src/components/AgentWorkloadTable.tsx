// Admin workload table: every agent, active/max_active with a progress bar.
"use client";

import { AgentWorkload } from "@/lib/types";

export function AgentWorkloadTable({ agents }: { agents: AgentWorkload[] }) {
  if (agents.length === 0) {
    return <p className="text-sm text-gray-500">No agents yet.</p>;
  }
  return (
    <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white shadow-sm">
      <table className="min-w-full text-sm">
        <thead className="bg-gray-50 text-left text-gray-500">
          <tr>
            <th className="px-4 py-2 font-medium">Agent</th>
            <th className="px-4 py-2 font-medium">Status</th>
            <th className="px-4 py-2 font-medium">Active orders</th>
            <th className="px-4 py-2 font-medium w-48">Load</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {agents.map((a) => (
            <tr key={a.agent_id}>
              <td className="px-4 py-2">
                <p className="font-medium">{a.name}</p>
                <p className="text-xs text-gray-500">{a.email}</p>
              </td>
              <td className="px-4 py-2">
                <span
                  className={`inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${
                    a.is_available
                      ? "bg-green-100 text-green-800"
                      : "bg-gray-100 text-gray-600"
                  }`}
                >
                  {a.is_available ? "Online" : "Offline"}
                </span>
              </td>
              <td className="px-4 py-2">
                {a.active_orders} / {a.max_active}
              </td>
              <td className="px-4 py-2">
                <div className="h-2 w-full rounded-full bg-gray-100">
                  <div
                    className={`h-2 rounded-full ${
                      a.active_orders >= a.max_active ? "bg-red-500" : "bg-blue-500"
                    }`}
                    style={{
                      width: `${Math.min(100, (a.active_orders / a.max_active) * 100)}%`,
                    }}
                  />
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
