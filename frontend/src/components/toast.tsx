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
  success: "border-emerald-200 bg-white text-emerald-800",
  error: "border-rose-200 bg-white text-rose-800",
  info: "border-slate-200 bg-white text-slate-700",
};

export function Toasts({
  toasts,
  onDismiss,
}: {
  toasts: Toast[];
  onDismiss: (id: number) => void;
}) {
  return (
    <div aria-live="polite" className="fixed bottom-4 right-4 z-50 flex w-[min(92vw,360px)] flex-col gap-2">
      {toasts.map((t) => (
        <button
          key={t.id}
          onClick={() => onDismiss(t.id)}
          className={`rounded-xl border px-4 py-3 text-left text-xs font-medium shadow-[0_8px_24px_rgba(15,23,42,0.12)] ${KIND_STYLE[t.kind]}`}
        >
          {t.message}
        </button>
      ))}
    </div>
  );
}
