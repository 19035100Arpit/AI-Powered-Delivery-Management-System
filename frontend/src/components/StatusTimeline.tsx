// Vertical status timeline for the order detail drawer. Renders the
// backend's order_status_history rows oldest-first with notes.
import type { StatusHistoryEntry } from "@/lib/types";
import { formatDateTime } from "@/lib/format";

const COLOR: Record<string, string> = {
  PENDING: "bg-amber-500",
  ASSIGNED: "bg-blue-500",
  ACCEPTED: "bg-indigo-500",
  PICKED_UP: "bg-purple-500",
  DELIVERED: "bg-green-500",
  CANCELLED: "bg-gray-400",
  DELIVERY_FAILED: "bg-red-500",
};

export function StatusTimeline({ history }: { history: StatusHistoryEntry[] }) {
  // Backend returns newest-first; display oldest-first (a timeline reads down).
  const rows = [...history].reverse();
  if (rows.length === 0) {
    return <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-500">No history yet.</p>;
  }
  return (
    <ol className="relative ml-2 space-y-5 border-l border-slate-200">
      {rows.map((h) => (
        <li key={h.id} className="relative ml-5 pb-1">
          <span
            className={`absolute -left-[27px] top-1 h-3 w-3 rounded-full border-2 border-white ring-1 ring-slate-200 ${COLOR[h.to_status] ?? "bg-slate-300"}`}
          />
          <p className="text-xs font-semibold text-slate-800">
            {h.from_status ? `${h.from_status} → ` : ""}
            {h.to_status}
          </p>
          <p className="mt-1 text-[11px] text-slate-400">{formatDateTime(h.changed_at)}</p>
          {h.note && <p className="mt-1 text-xs leading-5 text-slate-500">{h.note}</p>}
        </li>
      ))}
    </ol>
  );
}
