// Admin ReassignDialog: pick an eligible agent (available + under capacity)
// and confirm. Validation errors from the backend surface in the dialog.
"use client";

import { useEffect, useState } from "react";
import type { AgentWorkload, Order } from "@/lib/types";
import { apiGet } from "@/lib/api";
import { Icon } from "@/components/Icon";

export function ReassignDialog({
  order,
  onClose,
  onReassigned,
}: {
  order: Order | null;
  onClose: () => void;
  onReassigned: (message: string) => void;
}) {
  const [agentsResult, setAgentsResult] = useState<{
    orderId: number;
    agents: AgentWorkload[];
  } | null>(null);
  const [agentsError, setAgentsError] = useState<{ orderId: number; message: string } | null>(null);
  const [selectedAgent, setSelectedAgent] = useState<{ orderId: number; agentId: number } | null>(null);
  const [loading, setLoading] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    if (!order) return;
    let active = true;
    apiGet<AgentWorkload[]>("/admin/agents")
      .then((loadedAgents) => {
        if (active) setAgentsResult({ orderId: order.id, agents: loadedAgents });
      })
      .catch((e) => {
        if (active) {
          setAgentsError({
            orderId: order.id,
            message: e instanceof Error ? e.message : "Could not load agents.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [order]);

  if (!order) return null;

  const agentsLoading = agentsResult?.orderId !== order.id && agentsError?.orderId !== order.id;
  const agents = agentsResult?.orderId === order.id ? agentsResult.agents : [];
  const loadError = agentsError?.orderId === order.id ? agentsError.message : null;
  const error = actionError ?? loadError;
  const selected = selectedAgent?.orderId === order.id ? selectedAgent.agentId : null;
  const eligible = agents.filter(
    (a) => a.is_available && a.active_orders < a.max_active && a.agent_id !== order.agent_id
  );

  async function submit() {
    if (!order || !selected) return;
    setLoading(true);
    setActionError(null);
    const target = selected;
    try {
      const { apiPost } = await import("@/lib/api");
      await apiPost(`/admin/orders/${order.id}/reassign`, { agent_id: target });
      onReassigned(`Order #${order.id} reassigned to agent #${target}`);
      onClose();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Reassign failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6">
      <button aria-label="Close reassignment dialog" className="absolute inset-0 bg-slate-950/45 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative w-full max-w-md rounded-3xl border border-slate-200 bg-white p-5 shadow-2xl sm:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-orange-600">Assignment</p>
            <h2 className="mt-1 text-lg font-semibold text-slate-900">Reassign order #{order.id}</h2>
          </div>
          <button onClick={onClose} aria-label="Close dialog" className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50">
            <Icon name="close" size={17} />
          </button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Currently {order.status}
          {order.agent_id ? ` · agent #${order.agent_id}` : " · no agent"}
        </p>

        {error && (
          <p role="alert" className="mt-4 rounded-xl border border-rose-100 bg-rose-50 px-3 py-2.5 text-xs text-rose-700">{error}</p>
        )}

        <div className="mt-4 max-h-64 space-y-2 overflow-y-auto">
          {agentsLoading && (
            <p className="rounded-xl bg-slate-50 px-3 py-3 text-xs text-slate-500">Loading eligible agents…</p>
          )}
          {loadError && (
            <p className="rounded-xl bg-slate-50 px-3 py-3 text-xs text-slate-500">Agent availability could not be loaded.</p>
          )}
          {eligible.length === 0 && !agentsLoading && !loadError && (
            <p className="rounded-xl bg-slate-50 px-3 py-3 text-xs text-slate-500">No eligible agent is currently available under capacity.</p>
          )}
          {eligible.map((a) => (
            <button
              key={a.agent_id}
              onClick={() => setSelectedAgent({ orderId: order.id, agentId: a.agent_id })}
              className={`w-full rounded-xl border px-3.5 py-3 text-left text-sm transition ${
                selected === a.agent_id
                  ? "border-orange-300 bg-orange-50 ring-2 ring-orange-100"
                  : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"
              }`}
            >
              <span className="flex items-center justify-between gap-3">
                <span>
                  <span className="block font-semibold text-slate-800">{a.name}</span>
                  <span className="mt-0.5 block text-[11px] text-slate-500">{a.active_orders} of {a.max_active} active orders</span>
                </span>
                {selected === a.agent_id && <Icon name="check" size={17} className="text-orange-600" />}
              </span>
            </button>
          ))}
        </div>

        <div className="mt-5 flex justify-end gap-2 border-t border-slate-100 pt-4">
          <button onClick={onClose} className="rounded-xl border border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-600 hover:bg-slate-50">
            Cancel
          </button>
          <button
            onClick={submit}
            disabled={!selected || loading}
            className="rounded-xl bg-orange-500 px-4 py-2.5 text-xs font-semibold text-white hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Reassigning…" : "Reassign"}
          </button>
        </div>
      </div>
    </div>
  );
}
