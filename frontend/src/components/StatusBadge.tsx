// Status pill with per-status colour. Pure presentational — no state.
import type { OrderStatus } from "@/lib/types";

const STYLES: Record<OrderStatus, string> = {
  PENDING: "bg-amber-50 text-amber-700 border-amber-200",
  ASSIGNED: "bg-sky-50 text-sky-700 border-sky-200",
  ACCEPTED: "bg-indigo-50 text-indigo-700 border-indigo-200",
  PICKED_UP: "bg-violet-50 text-violet-700 border-violet-200",
  DELIVERED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  CANCELLED: "bg-slate-100 text-slate-600 border-slate-200",
  DELIVERY_FAILED: "bg-rose-50 text-rose-700 border-rose-200",
};

export function StatusBadge({ status }: { status: OrderStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide ${STYLES[status]}`}
    >
      {status.replace("_", " ")}
    </span>
  );
}
