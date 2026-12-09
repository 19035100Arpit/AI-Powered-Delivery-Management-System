// Order detail drawer (business): shows everything + StatusTimeline +
// a cancel button ONLY when the order is cancellable (PENDING/ASSIGNED/
// ACCEPTED — "before pickup"). The parent page owns refresh logic.
"use client";

import type { OrderDetail } from "@/lib/types";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { StatusTimeline } from "@/components/StatusTimeline";
import { Icon } from "@/components/Icon";
import { formatDateTime } from "@/lib/format";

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
    <div className="fixed inset-0 z-40 flex justify-end">
      <button aria-label="Close order details" className="absolute inset-0 bg-slate-950/45 backdrop-blur-[2px]" onClick={onClose} />
      <aside className="relative h-full w-full max-w-lg overflow-y-auto border-l border-slate-200 bg-white p-5 shadow-2xl sm:p-7">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-orange-600">Order detail</p>
            <h2 className="mt-1 text-xl font-semibold tracking-tight text-slate-900">#{detail.id}</h2>
            <p className="mt-1 text-xs text-slate-500">
              Created {formatDateTime(detail.created_at)}
            </p>
          </div>
          <button onClick={onClose} className="rounded-xl border border-slate-200 p-2 text-slate-500 hover:bg-slate-50" aria-label="Close">
            <Icon name="close" size={18} />
          </button>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          <StatusBadge status={detail.status} />
          <PriorityBadge priority={detail.priority} />
        </div>

        <dl className="mt-5 space-y-4 rounded-2xl bg-slate-50 p-4 text-sm">
          <Row label="Customer" value={`${detail.customer_name} · ${detail.customer_phone}`} />
          <Row label="Pickup" value={detail.pickup_address} icon="pin" />
          <Row label="Delivery" value={detail.delivery_address} icon="pin" />
          <Row label="Expected" value={formatDateTime(detail.expected_at)} icon="calendar" />
          <Row label="Agent" value={detail.agent_id ? `#${detail.agent_id}` : "Not assigned"} />
          {detail.rejected_agent_ids.length > 0 && (
            <Row label="Rejected by" value={detail.rejected_agent_ids.map((id) => `#${id}`).join(", ")} />
          )}
        </dl>

        {CANCELLABLE.has(detail.status) && (
          <button
            onClick={() => onCancel(detail.id)}
            disabled={cancelling}
            className="mt-5 w-full rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-semibold text-rose-700 transition hover:bg-rose-100 disabled:opacity-50"
          >
            {cancelling ? "Cancelling…" : "Cancel order"}
          </button>
        )}

        <h3 className="mt-7 text-sm font-semibold text-slate-800">Status timeline</h3>
        <div className="mt-3">
          <StatusTimeline history={detail.history} />
        </div>
      </aside>
    </div>
  );
}

function Row({
  label,
  value,
  icon,
}: {
  label: string;
  value: string;
  icon?: "pin" | "calendar";
}) {
  return (
    <div className="flex gap-3">
      <dt className="w-20 shrink-0 text-xs text-slate-400">{label}</dt>
      <dd className="flex min-w-0 flex-1 items-start gap-2 text-xs leading-5 text-slate-700">
        {icon && <Icon name={icon} size={15} className="mt-0.5 shrink-0 text-orange-600" />}
        <span className="break-words">{value}</span>
      </dd>
    </div>
  );
}
