// OrderTable — shared table for business/admin: search/filter/pagination
// live in the parent page (they differ per role); this renders rows and
// fires onOpen(order) for the detail drawer.
"use client";

import { Order, Paginated } from "@/lib/types";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";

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
    return <p className="p-4 text-sm text-gray-500">Loading orders…</p>;
  }
  if (!data || data.items.length === 0) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-8 text-center text-sm text-gray-500 shadow-sm">
        No orders match. Try clearing filters or create a new order.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="overflow-x-auto rounded-lg border border-gray-200 bg-white shadow-sm">
        <table className="min-w-full text-sm">
          <thead className="bg-gray-50 text-left text-gray-500">
            <tr>
              <th className="px-4 py-2 font-medium">#</th>
              <th className="px-4 py-2 font-medium">Customer</th>
              <th className="px-4 py-2 font-medium">Pickup → Delivery</th>
              <th className="px-4 py-2 font-medium">Priority</th>
              <th className="px-4 py-2 font-medium">Status</th>
              <th className="px-4 py-2 font-medium">Expected</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {data.items.map((o) => (
              <tr
                key={o.id}
                onClick={() => onOpen(o)}
                className="cursor-pointer hover:bg-gray-50"
              >
                <td className="px-4 py-2 font-mono text-xs">{o.id}</td>
                <td className="px-4 py-2">
                  <p className="font-medium">{o.customer_name}</p>
                  <p className="text-xs text-gray-500">{o.customer_phone}</p>
                </td>
                <td className="px-4 py-2 max-w-xs">
                  <p className="truncate text-xs">{o.pickup_address}</p>
                  <p className="truncate text-xs text-gray-500">→ {o.delivery_address}</p>
                </td>
                <td className="px-4 py-2"><PriorityBadge priority={o.priority} /></td>
                <td className="px-4 py-2"><StatusBadge status={o.status} /></td>
                <td className="px-4 py-2 text-xs">
                  {new Date(o.expected_at + "Z").toLocaleString("en-IN", {
                    dateStyle: "short",
                    timeStyle: "short",
                  })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between text-sm">
        <p className="text-gray-500">
          {data.total} order{data.total === 1 ? "" : "s"} · page {data.page} of {totalPages}
        </p>
        <div className="flex gap-2">
          <button
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
            className="rounded border border-gray-300 bg-white px-3 py-1 disabled:opacity-40 hover:bg-gray-50"
          >
            Previous
          </button>
          <button
            disabled={page >= totalPages}
            onClick={() => onPage(page + 1)}
            className="rounded border border-gray-300 bg-white px-3 py-1 disabled:opacity-40 hover:bg-gray-50"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
}
