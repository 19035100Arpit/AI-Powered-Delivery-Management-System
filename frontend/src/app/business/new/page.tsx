
// Business: create a new order (§11). The form generates a fresh UUID per
// mount used as the Idempotency-Key; submit is disabled while in flight.
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { OrderForm } from "@/components/OrderForm";
import { Toasts, useToasts } from "@/components/toast";
import { Icon } from "@/components/Icon";
import { PageHeading } from "@/components/PageHeading";

export default function NewOrderPage() {
  const { toasts, push, remove } = useToasts();
  return (
    <div className="mx-auto max-w-4xl">
      <PageHeading
        eyebrow="Business workspace"
        title="Create an order"
        description="Enter the delivery details below. Your order will follow the existing dispatch workflow."
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_260px]">
        <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_3px_14px_rgba(15,23,42,0.035)] sm:p-7">
          <OrderForm onCreated={(o) => push("success", `Order #${o.id} created — status ${o.status}`)} />
        </section>
        <aside className="h-fit rounded-2xl border border-orange-100 bg-orange-50/70 p-5">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white text-orange-600 shadow-sm">
            <Icon name="truck" size={19} />
          </span>
          <h2 className="mt-4 text-sm font-semibold text-slate-900">Order tracking</h2>
          <p className="mt-2 text-xs leading-5 text-slate-600">
            After submission, follow the order status and delivery timeline from your orders page.
          </p>
        </aside>
      </div>
      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}
