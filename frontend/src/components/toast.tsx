// Toast helper — minimal, dependency-free (no external library per the
// project's simplicity rule). Exposes useToasts() returning the toast list
// plus push/remove, and a <Toasts/> renderer the layouts mount.
"use client";

import { useCallback, useState } from "react";

export interface Toast {
  id: number;
  kind: "success" | "error" | "info";
  message: string;
}

export function useToasts() {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const push = useCallback((kind: Toast["kind"], message: string) => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, kind, message }]);
    // Auto-dismiss after 4s.
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4000);
  }, []);

  const remove = useCallback((id: number) => {
    setToasts((t) => t.filter((x) => x.id !== id));
  }, []);

  return { toasts, push, remove };
}

const KIND_STYLE: Record<Toast["kind"], string> = {
  success: "bg-green-600 text-white",
  error: "bg-red-600 text-white",
  info: "bg-gray-800 text-white",
};

export function Toasts({
  toasts,
  onDismiss,
}: {
  toasts: Toast[];
  onDismiss: (id: number) => void;
}) {
  return (
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
      {toasts.map((t) => (
        <button
          key={t.id}
          onClick={() => onDismiss(t.id)}
          className={`rounded-lg px-4 py-2 text-sm shadow-lg ${KIND_STYLE[t.kind]}`}
        >
          {t.message}
        </button>
      ))}
    </div>
  );
}
