// OrderTable — shared table for business/admin: search/filter/pagination
// live in the parent page (they differ per role); this renders rows and
// fires onOpen(order) for the detail drawer.
"use client";

import type { Order, Paginated } from "@/lib/types";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { FeedbackState } from "@/components/FeedbackState";
import { Icon } from "@/components/Icon";
import { formatDateTime } from "@/lib/format";

export function OrderTable({
  data,
  page,
  onPage,
  onOpen,
  loading,
}: {
  data: Paginated<Order> | null;
  page: number;
  onPage: (p: number) => void;
  onOpen: (order: Order) => void;
  loading: boolean;
}) {
  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  if (loading) {
    return <FeedbackState kind="loading" title="Loading orders" description="Fetching the latest delivery records." />;
  }
  if (!data || data.items.length === 0) {
    return (
      <FeedbackState
        kind="empty"
        title="No orders found"
        description="No orders match the current filters. Try changing the search or status filters."
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="overflow-hidden rounded-2xl border border-slate-200/80 bg-white shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
        <div className="overflow-x-auto">
          <table className="min-w-[850px] w-full text-sm">
            <thead className="border-b border-slate-100 bg-slate-50/80 text-left text-[10px] font-semibold uppercase tracking-[0.13em] text-slate-400">
              <tr>
                <th className="px-5 py-4 font-semibold">Order</th>
                <th className="px-5 py-4 font-semibold">Customer</th>
                <th className="px-5 py-4 font-semibold">Route</th>
                <th className="px-5 py-4 font-semibold">Priority</th>
                <th className="px-5 py-4 font-semibold">Status</th>
                <th className="px-5 py-4 font-semibold">Expected</th>
                <th className="px-5 py-4"><span className="sr-only">Open details</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.items.map((o) => (
                <tr key={o.id} className="transition-colors hover:bg-orange-50/30">
                  <td className="px-5 py-4 font-mono text-xs font-medium text-slate-500">#{o.id}</td>
                  <td className="px-5 py-4">
                    <p className="font-medium text-slate-800">{o.customer_name}</p>
                    <p className="mt-0.5 text-xs text-slate-500">{o.customer_phone}</p>
                  </td>
                  <td className="max-w-[280px] px-5 py-4">
                    <p className="truncate text-xs text-slate-700">{o.pickup_address}</p>
                    <p className="mt-1 truncate text-xs text-slate-400">to {o.delivery_address}</p>
                  </td>
                  <td className="px-5 py-4"><PriorityBadge priority={o.priority} /></td>
                  <td className="px-5 py-4"><StatusBadge status={o.status} /></td>
                  <td className="whitespace-nowrap px-5 py-4 text-xs text-slate-500">
                    {formatDateTime(o.expected_at, { dateStyle: "medium", timeStyle: "short" })}
                  </td>
                  <td className="px-5 py-4">
                    <button
                      onClick={() => onOpen(o)}
                      aria-label={`View order ${o.id}`}
                      className="rounded-lg border border-slate-200 p-2 text-slate-500 transition hover:border-orange-200 hover:bg-orange-50 hover:text-orange-700"
                    >
                      <Icon name="arrow-right" size={15} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pagination */}
      <div className="flex flex-col gap-3 text-xs sm:flex-row sm:items-center sm:justify-between">
        <p className="text-slate-500">
          {data.total} order{data.total === 1 ? "" : "s"} · page {data.page} of {totalPages}
        </p>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
            className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Previous
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => onPage(page + 1)}
            className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 font-medium text-slate-600 transition hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
