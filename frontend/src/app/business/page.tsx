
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
import { Toasts, useToasts } from "@/components/toast";
import { Icon } from "@/components/Icon";
import { PageHeading } from "@/components/PageHeading";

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

  const requestOrders = useCallback(async () => {
    const params = new URLSearchParams({ page: String(page), page_size: "10" });
    if (debouncedQ) params.set("q", debouncedQ);
    if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    return apiGet<Paginated<Order>>(`/orders?${params}`);
  }, [page, debouncedQ, status, priority]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await requestOrders());
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load orders");
    } finally {
      setLoading(false);
    }
  }, [requestOrders, push]);

  useEffect(() => {
    let active = true;
    requestOrders()
      .then((orders) => {
        if (active) setData(orders);
      })
      .catch((e) => {
        if (active) push("error", e instanceof Error ? e.message : "Failed to load orders");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [requestOrders, push]);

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

  const controlCls =
    "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-700 outline-none transition focus:border-orange-400 focus:ring-4 focus:ring-orange-100";

  return (
    <div className="space-y-6">
      <PageHeading
        eyebrow="Business workspace"
        title="My orders"
        description="Track delivery progress and manage orders placed by your business."
        action={
          <Link
            href="/business/new"
            className="inline-flex items-center gap-2 rounded-xl bg-orange-500 px-4 py-2.5 text-xs font-semibold text-white shadow-sm shadow-orange-200 transition hover:bg-orange-600"
          >
            <Icon name="plus" size={16} /> Create order
          </Link>
        }
      />

      <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_3px_14px_rgba(15,23,42,0.035)] sm:p-5">
        <div className="grid gap-3 md:grid-cols-[minmax(220px,1fr)_190px_180px_auto]">
          <label className="relative block">
            <span className="sr-only">Search my orders</span>
            <Icon name="search" size={17} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              value={q}
              onChange={(e) => { setLoading(true); setQ(e.target.value); }}
              placeholder="Search customer, phone, address or #id"
              className={`${controlCls} w-full pl-10`}
            />
          </label>
          <label>
            <span className="sr-only">Filter by status</span>
            <select className={`${controlCls} w-full`} value={status} onChange={(e) => { setLoading(true); setStatus(e.target.value); setPage(1); }}>
              <option value="">All statuses</option>
              {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
            </select>
          </label>
          <label>
            <span className="sr-only">Filter by priority</span>
            <select className={`${controlCls} w-full`} value={priority} onChange={(e) => { setLoading(true); setPriority(e.target.value); setPage(1); }}>
              <option value="">All priorities</option>
              {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </label>
          {(q || status || priority) && (
            <button
              onClick={() => { setLoading(true); setQ(""); setStatus(""); setPriority(""); setPage(1); }}
              className="h-10 rounded-xl px-3 text-xs font-semibold text-slate-500 transition hover:bg-slate-100 hover:text-slate-800"
            >
              Clear filters
            </button>
          )}
        </div>
      </section>

      <OrderTable data={data} page={page} onPage={(next) => { setLoading(true); setPage(next); }} onOpen={openDetail} loading={loading} />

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
