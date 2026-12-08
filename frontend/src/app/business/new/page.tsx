
// Business: create a new order (§11). The form generates a fresh UUID per
// mount used as the Idempotency-Key; submit is disabled while in flight.
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useState } from "react";
import { OrderForm } from "@/components/OrderForm";
import { Toasts, useToasts } from "@/components/toast";

export default function NewOrderPage() {
  const { toasts, push, remove } = useToasts();
  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">New order</h1>
        <p className="mt-1 text-sm text-gray-500">
          The order is auto-assigned to the best available agent on creation.
        </p>
      </div>
      <div className="rounded-lg border border-gray-200 bg-white p-6 shadow-sm">
        <OrderForm onCreated={(o) => push("success", `Order #${o.id} created — status ${o.status}`)} />
      </div>
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
