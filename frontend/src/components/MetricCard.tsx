import { Icon, type IconName } from "@/components/Icon";

export function MetricCard({
  label,
  value,
  tone = "default",
  icon,
}: {
  label: string;
  value: number | string;
  tone?: "default" | "warning" | "danger" | "success";
  icon: IconName;
}) {
  const tones = {
    default: "bg-slate-100 text-slate-600",
    warning: "bg-amber-50 text-amber-600",
    danger: "bg-rose-50 text-rose-600",
    success: "bg-emerald-50 text-emerald-600",
  };
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
      <div className="flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-500">{label}</p>
        <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${tones[tone]}`}>
          <Icon name={icon} size={18} />
        </span>
      </div>
      <p className="mt-3 text-[30px] font-semibold leading-none tracking-tight text-slate-950">{value}</p>
    </div>
  );
}
