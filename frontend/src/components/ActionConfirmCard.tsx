// ActionConfirmCard — shows one proposed reassign / priority change with
// Confirm and Cancel buttons (Phase 11). State machine:
// PENDING -> CONFIRMED | CANCELLED | FAILED (card reflects the outcome and
// buttons disappear once it is no longer PENDING — no re-confirm possible).
"use client";

import { PendingActionCard } from "@/lib/types";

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
        isPending ? "border-blue-300 bg-blue-50" : OUTCOME_STYLE[action.status] ?? "border-gray-200 bg-gray-50"
      }`}
    >
      <p className="font-medium">{humanParams(action)}</p>

      {isPending ? (
        <>
          <p className="mt-1 text-xs text-gray-600">
            Nothing happens until you confirm. Proposal expires{" "}
            {new Date(action.expires_at + "Z").toLocaleTimeString()}.
          </p>
          <div className="mt-2 flex gap-2">
            <button
              onClick={onConfirm}
              className="rounded-lg bg-green-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-green-700"
            >
              Confirm
            </button>
            <button
              onClick={onCancel}
              className="rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-xs font-medium text-gray-700 hover:bg-gray-100"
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
