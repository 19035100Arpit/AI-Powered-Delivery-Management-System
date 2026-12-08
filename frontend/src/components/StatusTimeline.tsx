// Vertical status timeline for the order detail drawer. Renders the
// backend's order_status_history rows oldest-first with notes.
import { StatusHistoryEntry } from "@/lib/types";

const COLOR: Record<string, string> = {
  PENDING: "bg-amber-500",
  ASSIGNED: "bg-blue-500",
  ACCEPTED: "bg-indigo-500",
  PICKED_UP: "bg-purple-500",
  DELIVERED: "bg-green-500",
  CANCELLED: "bg-gray-400",
  DELIVERY_FAILED: "bg-red-500",
};

function fmt(iso: string) {
  return new Date(iso + "Z").toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export function StatusTimeline({ history }: { history: StatusHistoryEntry[] }) {
  // Backend returns newest-first; display oldest-first (a timeline reads down).
  const rows = [...history].reverse();
  if (rows.length === 0) {
    return <p className="text-sm text-gray-500">No history yet.</p>;
  }
  return (
    <ol className="relative border-l border-gray-200 space-y-4 ml-2">
      {rows.map((h) => (
        <li key={h.id} className="ml-4">
          <span
            className={`absolute -left-1.5 h-3 w-3 rounded-full ${COLOR[h.to_status] ?? "bg-gray-300"}`}
          />
          <p className="text-sm font-medium">
            {h.from_status ? `${h.from_status} → ` : ""}
            {h.to_status}
          </p>
          <p className="text-xs text-gray-500">{fmt(h.changed_at)}</p>
          {h.note && <p className="text-xs text-gray-600 mt-0.5">{h.note}</p>}
        </li>
      ))}
    </ol>
  );
}
