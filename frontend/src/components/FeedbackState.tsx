import type { ReactNode } from "react";

import { Icon } from "@/components/Icon";

export function FeedbackState({
  kind,
  title,
  description,
  action,
}: {
  kind: "loading" | "empty" | "error";
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  const styles = {
    loading: "bg-slate-100 text-slate-500",
    empty: "bg-orange-50 text-orange-600",
    error: "bg-red-50 text-red-600",
  };

  return (
    <div
      role={kind === "error" ? "alert" : undefined}
      className="flex min-h-52 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-white px-6 py-10 text-center"
    >
      <span className={`mb-4 flex h-11 w-11 items-center justify-center rounded-2xl ${styles[kind]}`}>
        <Icon name={kind === "error" ? "alert" : kind === "loading" ? "clock" : "orders"} size={20} />
      </span>
      <p className="text-sm font-semibold text-slate-800">{title}</p>
      {description && <p className="mt-1 max-w-md text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
