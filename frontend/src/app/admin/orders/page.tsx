
// Admin: all orders — filters, search, pagination, detail view, Reassign
// dialog and priority change (§8/§11).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useCallback, useEffect, useState } from "react";
import { Order, OrderDetail, Paginated } from "@/lib/types";
import { apiGet, apiPost, ApiError } from "@/lib/api";
import { OrderTable } from "@/components/OrderTable";
import { ReassignDialog } from "@/components/ReassignDialog";
import { StatusTimeline } from "@/components/StatusTimeline";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { Toasts, useToasts } from "@/components/toast";

const STATUSES = ["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERED", "CANCELLED", "DELIVERY_FAILED"];
const PRIORITIES = ["NORMAL", "HIGH", "URGENT"];
// Priority change allowed on non-terminal orders (§8).
const CHANGEABLE = new Set(["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP"]);

export default function AdminOrdersPage() {
  const [data, setData] = useState<Paginated<Order> | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [debouncedQ, setDebouncedQ] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");

  const [reassignTarget, setReassignTarget] = useState<Order | null>(null);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const { toasts, push, remove } = useToasts();

  useEffect(() => {
    const t = setTimeout(() => { setDebouncedQ(q); setPage(1); }, 350);
    return () => clearTimeout(t);
  }, [q]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page: String(page), page_size: "10" });
      if (debouncedQ) params.set("q", debouncedQ);
      if (status) params.set("status", status);
      if (priority) params.set("priority", priority);
      setData(await apiGet<Paginated<Order>>(`/admin/orders?${params}`));
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [page, debouncedQ, status, priority, push]);

  useEffect(() => { load(); }, [load]);

  async function openDetail(order: Order) {
    try {
      setDetail(await apiGet<OrderDetail>(`/admin/orders/${order.id}`));
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load detail");
    }
  }

  async function changePriority(orderId: number, next: string) {
    try {
      await apiPost(`/admin/orders/${orderId}/priority`, { priority: next });
      push("success", `Order #${orderId} priority → ${next}`);
      if (detail?.id === orderId) openDetail({ id: orderId } as Order);
      load();
    } catch (e) {
      push("error", e instanceof ApiError ? e.message : "Priority change failed");
    }
  }

  const selectCls =
    "rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">All orders</h1>
        <a href="/admin" className="text-sm text-blue-600 hover:underline">← Dashboard</a>
      </div>

      <div className="flex flex-wrap gap-2">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search customer, phone, address or #id…"
          className="w-72 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
        />
        <select className={selectCls} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">All statuses</option>
          {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <select className={selectCls} value={priority} onChange={(e) => { setPriority(e.target.value); setPage(1); }}>
          <option value="">All priorities</option>
          {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
      </div>

      <OrderTable data={data} page={page} onPage={setPage} onOpen={openDetail} loading={loading} />

      {/* Detail modal: info + reassign/priority actions + timeline */}
      {detail && (
        <div className="fixed inset-0 z-40 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-black/30" onClick={() => setDetail(null)} />
          <div className="relative max-h-[85vh] w-full max-w-lg overflow-y-auto rounded-lg bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between">
              <div>
                <h2 className="text-lg font-semibold">Order #{detail.id}</h2>
                <p className="text-sm text-gray-500">
                  {detail.customer_name} · {detail.customer_phone}
                </p>
              </div>
              <button onClick={() => setDetail(null)} className="rounded p-1 text-gray-400 hover:bg-gray-100" aria-label="Close">✕</button>
            </div>
            <div className="mt-3 flex gap-2">
              <StatusBadge status={detail.status} />
              <PriorityBadge priority={detail.priority} />
              <span className="text-sm text-gray-500">
                Agent: {detail.agent_id ? `#${detail.agent_id}` : "none"}
              </span>
            </div>
            <dl className="mt-3 space-y-1 text-sm">
              <p><span className="text-gray-500">Pickup:</span> {detail.pickup_address}</p>
              <p><span className="text-gray-500">Delivery:</span> {detail.delivery_address}</p>
              <p><span className="text-gray-500">Expected:</span> {new Date(detail.expected_at + "Z").toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}</p>
            </dl>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                onClick={() => { setDetail(null); setReassignTarget(detail); }}
                disabled={["DELIVERED", "CANCELLED", "DELIVERY_FAILED"].includes(detail.status)}
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-40"
                title={["DELIVERED", "CANCELLED", "DELIVERY_FAILED"].includes(detail.status) ? "Terminal order — nothing to reassign" : ""}
              >
                Reassign
              </button>
              {CHANGEABLE.has(detail.status) && (
                <select
                  className={selectCls}
                  value={detail.priority}
                  onChange={(e) => changePriority(detail.id, e.target.value)}
                >
                  {PRIORITIES.map((p) => <option key={p} value={p}>Priority: {p}</option>)}
                </select>
              )}
            </div>

            <h3 className="mt-5 text-sm font-semibold text-gray-700">Status timeline</h3>
            <div className="mt-3">
              <StatusTimeline history={detail.history} />
            </div>
          </div>
        </div>
      )}

      <ReassignDialog
        order={reassignTarget}
        onClose={() => setReassignTarget(null)}
        onReassigned={(msg) => { push("success", msg); load(); }}
      />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
