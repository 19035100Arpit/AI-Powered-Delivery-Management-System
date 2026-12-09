// ActionConfirmCard — shows one proposed reassign / priority change with
// Confirm and Cancel buttons (Phase 11). State machine:
// PENDING -> CONFIRMED | CANCELLED | FAILED (card reflects the outcome and
// buttons disappear once it is no longer PENDING — no re-confirm possible).
"use client";

import type { PendingActionCard } from "@/lib/types";
import { formatDateTime } from "@/lib/format";

function humanParams(action: PendingActionCard): string {
  const p = action.params ?? {};
  if (action.type === "REASSIGN") {
    return `Move order #${p.order_id} to agent #${p.agent_id}`;
  }
  return `Change order #${p.order_id} priority to ${p.priority}`;
}

const OUTCOME_STYLE: Record<string, string> = {
  CONFIRMED: "bg-green-50 text-green-700 border-green-200",
  CANCELLED: "bg-gray-50 text-gray-600 border-gray-200",
  FAILED: "bg-red-50 text-red-700 border-red-200",
  EXPIRED: "bg-amber-50 text-amber-700 border-amber-200",
};

export function ActionConfirmCard({
  action,
  onConfirm,
  onCancel,
}: {
  action: PendingActionCard;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const isPending = action.status === "PENDING";

  return (
    <div
      className={`mt-2 rounded-lg border p-3 text-sm ${
        isPending ? "border-orange-200 bg-orange-50" : OUTCOME_STYLE[action.status] ?? "border-slate-200 bg-slate-50"
      }`}
    >
      <p className="font-semibold text-slate-800">{humanParams(action)}</p>

      {isPending ? (
        <>
          <p className="mt-1.5 text-xs leading-5 text-slate-600">
            Nothing happens until you confirm. Proposal expires{" "}
            {formatDateTime(action.expires_at, { timeStyle: "short" })}.
          </p>
          <div className="mt-2 flex gap-2">
            <button
              onClick={onConfirm}
              className="rounded-lg bg-orange-500 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-600"
            >
              Confirm
            </button>
            <button
              onClick={onCancel}
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
            >
              Cancel
            </button>
          </div>
        </>
      ) : (
        <p className="mt-1 text-xs">
          {action.status}
          {action.result ? `: ${action.result}` : ""}
        </p>
      )}
    </div>
  );
}
