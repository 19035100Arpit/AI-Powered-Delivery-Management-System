
// Admin: all orders — filters, search, pagination, detail view, Reassign
// dialog and priority change (§8/§11).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useCallback, useEffect, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Order, OrderDetail, Paginated } from "@/lib/types";
import { apiGet, apiPost, ApiError } from "@/lib/api";
import { OrderTable } from "@/components/OrderTable";
import { ReassignDialog } from "@/components/ReassignDialog";
import { StatusTimeline } from "@/components/StatusTimeline";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { Toasts, useToasts } from "@/components/toast";
import { Icon } from "@/components/Icon";
import { PageHeading } from "@/components/PageHeading";
import { formatDateTime } from "@/lib/format";

const STATUSES = ["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP", "DELIVERED", "CANCELLED", "DELIVERY_FAILED"];
const PRIORITIES = ["NORMAL", "HIGH", "URGENT"];
const STATUS_GROUPS = [
  { value: "ACTIVE", label: "Active orders" },
  { value: "FAILED_CANCELLED", label: "Failed / cancelled" },
  { value: "DELAYED", label: "Delayed orders" },
];
// Priority change allowed on non-terminal orders (§8).
const CHANGEABLE = new Set(["PENDING", "ASSIGNED", "ACCEPTED", "PICKED_UP"]);

export default function AdminOrdersPage() {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchParamsText = searchParams.toString();
  const initialParams = new URLSearchParams(searchParamsText);
  const initialPage = Number(initialParams.get("page") ?? 1);
  const initialStatus = initialParams.get("delayed") === "true"
    ? "DELAYED"
    : initialParams.get("status") ?? "";
  const [data, setData] = useState<Paginated<Order> | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(Number.isInteger(initialPage) && initialPage > 0 ? initialPage : 1);
  const [q, setQ] = useState(initialParams.get("q") ?? "");
  const [debouncedQ, setDebouncedQ] = useState(initialParams.get("q") ?? "");
  const [status, setStatus] = useState(initialStatus);
  const [priority, setPriority] = useState(initialParams.get("priority") ?? "");

  const [reassignTarget, setReassignTarget] = useState<Order | null>(null);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const { toasts, push, remove } = useToasts();

  useEffect(() => {
    if (q === debouncedQ) return;
    const t = setTimeout(() => { setDebouncedQ(q); setPage(1); }, 350);
    return () => clearTimeout(t);
  }, [debouncedQ, q]);

  const requestOrders = useCallback(async () => {
    const params = new URLSearchParams({ page: String(page), page_size: "10" });
    if (debouncedQ) params.set("q", debouncedQ);
    if (status === "DELAYED") params.set("delayed", "true");
    else if (status) params.set("status", status);
    if (priority) params.set("priority", priority);
    return apiGet<Paginated<Order>>(`/admin/orders?${params}`);
  }, [page, debouncedQ, status, priority]);

  useEffect(() => {
    const params = new URLSearchParams(searchParamsText);
    params.delete("status");
    params.delete("delayed");
    if (status === "DELAYED") params.set("delayed", "true");
    else if (status) params.set("status", status);
    if (q) params.set("q", q);
    else params.delete("q");
    if (priority) params.set("priority", priority);
    else params.delete("priority");
    if (page > 1) params.set("page", String(page));
    else params.delete("page");
    const nextSearch = params.toString();
    if (nextSearch !== searchParamsText) {
      router.replace(`${pathname}${nextSearch ? `?${nextSearch}` : ""}`, { scroll: false });
    }
  }, [page, pathname, priority, q, router, searchParamsText, status]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await requestOrders());
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [requestOrders, push, setData, setLoading]);

  useEffect(() => {
    let active = true;
    requestOrders()
      .then((orders) => {
        if (active) setData(orders);
      })
      .catch((e) => {
        if (active) push("error", e instanceof Error ? e.message : "Failed to load");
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

  const controlCls =
    "h-10 rounded-xl border border-slate-200 bg-white px-3 text-sm text-slate-700 outline-none transition focus:border-orange-400 focus:ring-4 focus:ring-orange-100";

  return (
    <div className="space-y-6">
      <PageHeading
        eyebrow="Order management"
        title="All orders"
        description="Search, review, and manage delivery activity across the operation."
      />

      <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_3px_14px_rgba(15,23,42,0.035)] sm:p-5">
        <div className="grid gap-3 md:grid-cols-[minmax(220px,1fr)_190px_180px]">
          <label className="relative block">
            <span className="sr-only">Search orders</span>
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
              {STATUS_GROUPS.map((group) => (
                <option key={group.value} value={group.value}>{group.label}</option>
              ))}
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
        </div>
      </section>

      <OrderTable data={data} page={page} onPage={(next) => { setLoading(true); setPage(next); }} onOpen={openDetail} loading={loading} />

      {/* Detail modal: info + reassign/priority actions + timeline */}
      {detail && (
        <div className="fixed inset-0 z-40 flex items-center justify-center p-3 sm:p-6">
          <button aria-label="Close order detail" className="absolute inset-0 bg-slate-950/45 backdrop-blur-[2px]" onClick={() => setDetail(null)} />
          <div className="relative max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-3xl border border-slate-200 bg-white p-5 shadow-2xl sm:p-7">
            <div className="flex items-start justify-between gap-4">
              <div>
                <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-orange-600">Order detail</p>
                <h2 className="mt-1 text-xl font-semibold tracking-tight text-slate-900">#{detail.id}</h2>
                <p className="mt-1 text-sm text-slate-500">
                  {detail.customer_name} · {detail.customer_phone}
                </p>
              </div>
              <button onClick={() => setDetail(null)} className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50" aria-label="Close">
                <Icon name="close" size={18} />
              </button>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <StatusBadge status={detail.status} />
              <PriorityBadge priority={detail.priority} />
              <span className="inline-flex items-center rounded-full bg-slate-50 px-3 py-1 text-[11px] font-medium text-slate-600">
                Agent: {detail.agent_id ? `#${detail.agent_id}` : "none"}
              </span>
            </div>
            <dl className="mt-5 space-y-3 rounded-2xl bg-slate-50 p-4 text-sm">
              <div><dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Pickup</dt><dd className="mt-1 text-slate-700">{detail.pickup_address}</dd></div>
              <div><dt className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">Delivery</dt><dd className="mt-1 text-slate-700">{detail.delivery_address}</dd></div>
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Icon name="calendar" size={15} />
                <dt className="font-medium">Expected</dt>
                <dd>{formatDateTime(detail.expected_at)}</dd>
              </div>
            </dl>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                onClick={() => { setDetail(null); setReassignTarget(detail); }}
                disabled={["DELIVERED", "CANCELLED", "DELIVERY_FAILED"].includes(detail.status)}
                className="rounded-xl bg-orange-500 px-4 py-2.5 text-xs font-semibold text-white hover:bg-orange-600 disabled:opacity-40"
                title={["DELIVERED", "CANCELLED", "DELIVERY_FAILED"].includes(detail.status) ? "Terminal order — nothing to reassign" : ""}
              >
                Reassign
              </button>
              {CHANGEABLE.has(detail.status) && (
                <select
                  className={`${controlCls} min-w-48`}
                  value={detail.priority}
                  onChange={(e) => changePriority(detail.id, e.target.value)}
                >
                  {PRIORITIES.map((p) => <option key={p} value={p}>Priority: {p}</option>)}
                </select>
              )}
            </div>

            <h3 className="mt-6 text-sm font-semibold text-slate-800">Status timeline</h3>
            <div className="mt-3">
              <StatusTimeline history={detail.history} />
            </div>
          </div>
        </div>
      )}

      <ReassignDialog
        key={reassignTarget?.id ?? "closed"}
        order={reassignTarget}
        onClose={() => setReassignTarget(null)}
        onReassigned={(msg) => { push("success", msg); load(); }}
      />
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
