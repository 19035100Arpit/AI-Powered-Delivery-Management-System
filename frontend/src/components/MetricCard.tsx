// Metric card for the admin dashboard — one number + label.
export function MetricCard({
  label,
  value,
  tone = "default",
}: {
  label: string;
  value: number | string;
  tone?: "default" | "warning" | "danger" | "success";
}) {
  const tones = {
    default: "border-gray-200",
    warning: "border-amber-300 bg-amber-50",
    danger: "border-red-300 bg-red-50",
    success: "border-green-300 bg-green-50",
  };
  return (
    <div className={`rounded-lg border bg-white p-4 shadow-sm ${tones[tone]}`}>
      <p className="text-sm text-gray-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
    </div>
  );
}
