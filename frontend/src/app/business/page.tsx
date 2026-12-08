
// Business dashboard: orders table with search/filters/pagination + the
// detail drawer (timeline + cancel). All data via the backend API.
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Order, OrderDetail, Paginated } from "@/lib/types";
import { apiGet, apiPost, ApiError } from "@/lib/api";
import { OrderTable } from "@/components/OrderTable";
import { OrderDetailDrawer } from "@/components/OrderDetailDrawer";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { Toasts, useToasts } from "@/components/toast";

const STATUSES = ["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERED", "CANCELLED", "DELIVERY_FAILED"];
const PRIORITIES = ["NORMAL", "HIGH", "URGENT"];

export default function BusinessOrdersPage() {
  const [data, setData] = useState<Paginated<Order> | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [priority, setPriority] = useState("");
  // Debounced q actually sent to the API (search fires as you type).
  const [debouncedQ, setDebouncedQ] = useState("");

  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [cancelling, setCancelling] = useState(false);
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
      setData(await apiGet<Paginated<Order>>(`/orders?${params}`));
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load orders");
    } finally {
      setLoading(false);
    }
  }, [page, debouncedQ, status, priority, push]);

  useEffect(() => { load(); }, [load]);

  async function openDetail(order: Order) {
    try {
      setDetail(await apiGet<OrderDetail>(`/orders/${order.id}`));
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load detail");
    }
  }

  async function cancel(orderId: number) {
    setCancelling(true);
    try {
      await apiPost(`/orders/${orderId}/cancel`);
      push("success", `Order #${orderId} cancelled`);
      setDetail(null);
      load();
    } catch (e) {
      push("error", e instanceof ApiError ? e.message : "Cancel failed");
    } finally {
      setCancelling(false);
    }
  }

  const selectCls =
    "rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">My orders</h1>
        <Link
          href="/business/new"
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
        >
          + New order
        </Link>
      </div>

      {/* Search + filters */}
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
        {(q || status || priority) && (
          <button
            onClick={() => { setQ(""); setStatus(""); setPriority(""); setPage(1); }}
            className="rounded-lg px-3 py-2 text-sm text-gray-500 hover:bg-gray-100"
          >
            Clear
          </button>
        )}
      </div>

      <OrderTable data={data} page={page} onPage={setPage} onOpen={openDetail} loading={loading} />

      <OrderDetailDrawer
        detail={detail}
        onClose={() => setDetail(null)}
        onCancel={cancel}
        cancelling={cancelling}
      />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
