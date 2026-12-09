// OrderForm (business /new): full validation, a fresh UUID per mount as the
// Idempotency-Key (retry-safe duplicate prevention, §8), submit disabled
// while sending. Inline validation errors + API errors via toast in parent.
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Order } from "@/lib/types";

interface FormState {
  customer_name: string;
  customer_phone: string;
  pickup_address: string;
  pickup_lat: string;
  pickup_lng: string;
  delivery_address: string;
  delivery_lat: string;
  delivery_lng: string;
  expected_at: string;
  priority: "NORMAL" | "HIGH" | "URGENT";
}

const EMPTY: FormState = {
  customer_name: "",
  customer_phone: "",
  pickup_address: "",
  pickup_lat: "28.6315",
  pickup_lng: "77.2167",
  delivery_address: "",
  delivery_lat: "28.6519",
  delivery_lng: "77.1900",
  expected_at: "",
  priority: "NORMAL",
};

export function OrderForm({ onCreated }: { onCreated?: (order: Order) => void }) {
  const router = useRouter();
  // Fresh key per form mount: the SAME key is reused for automatic retries
  // of this exact submit, while a page reload starts a new order.
  const [idempotencyKey] = useState(() =>
    typeof crypto !== "undefined" ? crypto.randomUUID() : `${Date.now()}-fallback`
  );
  const [form, setForm] = useState<FormState>(EMPTY);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);

  const set = (k: keyof FormState) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));

  // Client-side validation mirroring the backend Pydantic rules.
  const validate = (): boolean => {
    const errs: Record<string, string> = {};
    if (!form.customer_name.trim()) errs.customer_name = "Customer name is required";
    if (!/^\d{10,15}$/.test(form.customer_phone.trim()))
      errs.customer_phone = "Phone must be 10–15 digits";
    if (!form.pickup_address.trim()) errs.pickup_address = "Pickup address is required";
    if (!form.delivery_address.trim()) errs.delivery_address = "Delivery address is required";
    for (const [k, label] of [
      ["pickup_lat", "Pickup latitude"], ["pickup_lng", "Pickup longitude"],
      ["delivery_lat", "Delivery latitude"], ["delivery_lng", "Delivery longitude"],
    ] as const) {
      const v = Number(form[k]);
      if (Number.isNaN(v)) errs[k] = `${label} must be a number`;
    }
    if (Number(form.pickup_lat) < -90 || Number(form.pickup_lat) > 90)
      errs.pickup_lat = "Latitude must be between -90 and 90";
    if (Number(form.delivery_lat) < -90 || Number(form.delivery_lat) > 90)
      errs.delivery_lat = "Latitude must be between -90 and 90";
    if (!form.expected_at) errs.expected_at = "Expected delivery time is required";
    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setApiError(null);
    if (!validate()) return;
    setSubmitting(true);
    try {
      const { apiPost } = await import("@/lib/api");
      const order = await apiPost<Order>("/orders", {
        customer_name: form.customer_name.trim(),
        customer_phone: form.customer_phone.trim(),
        pickup_address: form.pickup_address.trim(),
        pickup_lat: Number(form.pickup_lat),
        pickup_lng: Number(form.pickup_lng),
        delivery_address: form.delivery_address.trim(),
        delivery_lat: Number(form.delivery_lat),
        delivery_lng: Number(form.delivery_lng),
        expected_at: new Date(form.expected_at).toISOString(),
        priority: form.priority,
      }, { "Idempotency-Key": idempotencyKey });
      onCreated?.(order);
      router.push("/business"); // the new order is visible in the table
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  }

  const inputCls =
    "mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-800 outline-none transition placeholder:text-slate-400 focus:border-orange-400 focus:ring-4 focus:ring-orange-100";

  return (
    <form onSubmit={submit} className="space-y-5">
      {apiError && (
        <p role="alert" className="rounded-xl border border-rose-100 bg-rose-50 px-4 py-3 text-sm text-rose-700">{apiError}</p>
      )}

      <Field id="customer_name" label="Customer name" error={errors.customer_name}>
        <input id="customer_name" className={inputCls} value={form.customer_name} onChange={set("customer_name")} placeholder="e.g. Asha Sharma" />
      </Field>

      <Field id="customer_phone" label="Customer phone" error={errors.customer_phone}>
        <input id="customer_phone" type="tel" inputMode="numeric" className={inputCls} value={form.customer_phone} onChange={set("customer_phone")} placeholder="10–15 digits" />
      </Field>

      <Field id="pickup_address" label="Pickup address" error={errors.pickup_address}>
        <input id="pickup_address" className={inputCls} value={form.pickup_address} onChange={set("pickup_address")} placeholder="Street, area, city" />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field id="pickup_lat" label="Pickup latitude" error={errors.pickup_lat}>
          <input id="pickup_lat" inputMode="decimal" className={inputCls} value={form.pickup_lat} onChange={set("pickup_lat")} />
        </Field>
        <Field id="pickup_lng" label="Pickup longitude" error={errors.pickup_lng}>
          <input id="pickup_lng" inputMode="decimal" className={inputCls} value={form.pickup_lng} onChange={set("pickup_lng")} />
        </Field>
      </div>

      <Field id="delivery_address" label="Delivery address" error={errors.delivery_address}>
        <input id="delivery_address" className={inputCls} value={form.delivery_address} onChange={set("delivery_address")} placeholder="Street, area, city" />
      </Field>
      <div className="grid grid-cols-2 gap-3">
        <Field id="delivery_lat" label="Delivery latitude" error={errors.delivery_lat}>
          <input id="delivery_lat" inputMode="decimal" className={inputCls} value={form.delivery_lat} onChange={set("delivery_lat")} />
        </Field>
        <Field id="delivery_lng" label="Delivery longitude" error={errors.delivery_lng}>
          <input id="delivery_lng" inputMode="decimal" className={inputCls} value={form.delivery_lng} onChange={set("delivery_lng")} />
        </Field>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="expected_at" label="Expected delivery time" error={errors.expected_at}>
          <input id="expected_at" type="datetime-local" className={inputCls} value={form.expected_at} onChange={set("expected_at")} />
        </Field>
        <Field id="priority" label="Priority">
          <select id="priority" className={inputCls} value={form.priority} onChange={set("priority")}>
            <option value="NORMAL">NORMAL</option>
            <option value="HIGH">HIGH</option>
            <option value="URGENT">URGENT</option>
          </select>
        </Field>
      </div>

      <button
        type="submit"
        disabled={submitting}
        className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-orange-500 px-4 py-3 text-sm font-semibold text-white shadow-sm shadow-orange-200 transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {submitting ? "Creating order…" : "Create order"}
      </button>
    </form>
  );
}

function Field({
  id,
  label,
  error,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label htmlFor={id} className="text-xs font-semibold text-slate-700">{label}</label>
      {children}
      {error && <p id={`${id}-error`} className="mt-1.5 text-xs text-rose-600">{error}</p>}
    </div>
  );
}
