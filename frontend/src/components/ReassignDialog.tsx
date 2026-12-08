// Admin ReassignDialog: pick an eligible agent (available + under capacity)
// and confirm. Validation errors from the backend surface in the dialog.
"use client";

import { useEffect, useState } from "react";
import { AgentWorkload, Order } from "@/lib/types";
import { apiGet } from "@/lib/api";

export function ReassignDialog({
  order,
  onClose,
  onReassigned,
}: {
  order: Order | null;
  onClose: () => void;
  onReassigned: (message: string) => void;
}) {
  const [agents, setAgents] = useState<AgentWorkload[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load agents fresh each time the dialog opens.
  useEffect(() => {
    if (!order) return;
    setSelected(null);
    setError(null);
    apiGet<AgentWorkload[]>("/admin/agents")
      .then(setAgents)
      .catch((e) => setError(e.message));
  }, [order]);

  if (!order) return null;

  const eligible = agents.filter(
    (a) => a.is_available && a.active_orders < a.max_active && a.agent_id !== order.agent_id
  );

  async function submit() {
    if (!order || !selected) return;
    setLoading(true);
    setError(null);
    const target = selected;
    try {
      const { apiPost } = await import("@/lib/api");
      await apiPost(`/admin/orders/${order.id}/reassign`, { agent_id: target });
      onReassigned(`Order #${order.id} reassigned to agent #${target}`);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Reassign failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/30" onClick={onClose} />
      <div className="relative w-full max-w-sm rounded-lg bg-white p-6 shadow-xl">
        <h2 className="text-lg font-semibold">Reassign order #{order.id}</h2>
        <p className="mt-1 text-sm text-gray-500">
          Currently {order.status}
          {order.agent_id ? ` · agent #${order.agent_id}` : " · no agent"}
        </p>

        {error && (
          <p className="mt-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>
        )}

        <div className="mt-4 max-h-56 space-y-1 overflow-y-auto">
          {eligible.length === 0 && !error && (
            <p className="text-sm text-gray-500">No eligible agent (available + under capacity).</p>
          )}
          {eligible.map((a) => (
            <button
              key={a.agent_id}
              onClick={() => setSelected(a.agent_id)}
              className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${
                selected === a.agent_id
                  ? "border-blue-500 bg-blue-50"
                  : "border-gray-200 hover:bg-gray-50"
              }`}
            >
              <span className="font-medium">{a.name}</span>
              <span className="float-right text-gray-500">
                {a.active_orders}/{a.max_active}
              </span>
            </button>
          ))}
        </div>

        <div className="mt-5 flex justify-end gap-2">
          <button onClick={onClose} className="rounded-lg border border-gray-300 px-4 py-2 text-sm hover:bg-gray-50">
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={!selected || loading}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            {loading ? "Reassigning…" : "Reassign"}
          </button>
        </div>
      </div>
    </div>
  );
}
