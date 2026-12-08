// Priority pill — red/amber/gray for URGENT/HIGH/NORMAL.
import { Priority } from "@/lib/types";

const STYLES: Record<Priority, string> = {
  URGENT: "bg-red-600 text-white border-red-600",
  HIGH: "bg-orange-100 text-orange-800 border-orange-200",
  NORMAL: "bg-gray-100 text-gray-600 border-gray-200",
};

export function PriorityBadge({ priority }: { priority: Priority }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${STYLES[priority]}`}
    >
      {priority}
    </span>
  );
}
