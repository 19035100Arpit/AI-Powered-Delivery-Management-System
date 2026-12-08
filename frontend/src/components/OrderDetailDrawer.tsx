// Order detail drawer (business): shows everything + StatusTimeline +
// a cancel button ONLY when the order is cancellable (PENDING/ASSIGNED/
// ACCEPTED — "before pickup"). The parent page owns refresh logic.
"use client";

import { Order, OrderDetail } from "@/lib/types";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { StatusTimeline } from "@/components/StatusTimeline";

const CANCELLABLE = new Set(["PENDING", "ASSIGNED", "ACCEPTED"]);

export function OrderDetailDrawer({
  detail,
  onClose,
  onCancel,
  cancelling,
}: {
  detail: OrderDetail | null;
  onClose: () => void;
  onCancel: (id: number) => void;
  cancelling: boolean;
}) {
  if (!detail) return null;

  return (
    <div className="fixed inset-0 z-40 flex">
      {/* Backdrop */}
      <div className="flex-1 bg-black/30" onClick={onClose} />
      {/* Panel */}
      <aside className="w-full max-w-md bg-white shadow-xl overflow-y-auto p-6">
        <div className="flex items-start justify-between">
          <div>
            <h2 className="text-lg font-semibold">Order #{detail.id}</h2>
            <p className="text-sm text-gray-500">
              Created {new Date(detail.created_at + "Z").toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}
            </p>
          </div>
          <button onClick={onClose} className="rounded p-1 text-gray-400 hover:bg-gray-100 hover:text-gray-600" aria-label="Close">
            ✕
          </button>
        </div>

        <div className="mt-3 flex gap-2">
          <StatusBadge status={detail.status} />
          <PriorityBadge priority={detail.priority} />
        </div>

        <dl className="mt-4 space-y-2 text-sm">
          <Row label="Customer" value={`${detail.customer_name} · ${detail.customer_phone}`} />
          <Row label="Pickup" value={detail.pickup_address} />
          <Row label="Delivery" value={detail.delivery_address} />
          <Row
            label="Expected"
            value={new Date(detail.expected_at + "Z").toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}
          />
          <Row label="Agent" value={detail.agent_id ? `#${detail.agent_id}` : "Not assigned"} />
          {detail.rejected_agent_ids.length > 0 && (
            <Row label="Rejected by" value={detail.rejected_agent_ids.map((id) => `#${id}`).join(", ")} />
          )}
        </dl>

        {CANCELLABLE.has(detail.status) && (
          <button
            onClick={() => onCancel(detail.id)}
            disabled={cancelling}
            className="mt-5 w-full rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
          >
            {cancelling ? "Cancelling…" : "Cancel order"}
          </button>
        )}

        <h3 className="mt-6 text-sm font-semibold text-gray-700">Status timeline</h3>
        <div className="mt-3">
          <StatusTimeline history={detail.history} />
        </div>
      </aside>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex gap-2">
      <dt className="w-24 shrink-0 text-gray-500">{label}</dt>
      <dd className="flex-1">{value}</dd>
    </div>
  );
}
