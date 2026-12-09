
// Agent dashboard (§11): availability toggle + own order cards. Each card
// shows ONLY the buttons that are valid next steps for its status:
//   ASSIGNED  → Accept / Reject
//   ACCEPTED  → Picked up
//   PICKED_UP → Delivered / Delivery failed
// Going offline pushes ASSIGNED/ACCEPTED orders back to the pool (backend).
"use client";

// Never prerender: dashboards are cookie-authed and must hit middleware every request.
export const dynamic = "force-dynamic";

import { useCallback, useEffect, useState } from "react";
import { Order } from "@/lib/types";
import { apiGet, apiPost, ApiError } from "@/lib/api";
import { PriorityBadge } from "@/components/PriorityBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { Toasts, useToasts } from "@/components/toast";
import { FeedbackState } from "@/components/FeedbackState";
import { Icon } from "@/components/Icon";
import { PageHeading } from "@/components/PageHeading";
import { formatDateTime } from "@/lib/format";

interface Profile {
  user_id: number;
  name: string;
  is_available: boolean;
  max_active: number;
}

export default function AgentDashboardPage() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyOrder, setBusyOrder] = useState<number | null>(null);
  const { toasts, push, remove } = useToasts();

  const requestDashboard = useCallback(
    () =>
      Promise.all([
        apiGet<Profile>("/agent/me"),
        apiGet<Order[]>("/agent/orders"),
      ]),
    [],
  );

  const load = useCallback(async () => {
    try {
      const [p, o] = await requestDashboard();
      setProfile(p);
      setOrders(o);
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load");
    }
  }, [push, requestDashboard]);

  useEffect(() => {
    let active = true;
    requestDashboard()
      .then(([nextProfile, nextOrders]) => {
        if (active) {
          setProfile(nextProfile);
          setOrders(nextOrders);
        }
      })
      .catch((e) => {
        if (active) push("error", e instanceof Error ? e.message : "Failed to load");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [push, requestDashboard]);

  async function toggleAvailability() {
    if (!profile) return;
    const next = !profile.is_available;
    try {
      const res = await apiPost<{ is_available: boolean; message: string }>(
        "/agent/availability", { is_available: next }
      );
      setProfile({ ...profile, is_available: res.is_available });
      push("success", res.message);
      load(); // offline push may have changed the queue
    } catch (e) {
      push("error", e instanceof ApiError ? e.message : "Toggle failed");
    }
  }

  async function act(orderId: number, path: string, okMessage: string, body?: unknown) {
    setBusyOrder(orderId);
    try {
      await apiPost(`/agent/orders/${orderId}/${path}`, body);
      push("success", okMessage);
      await load();
    } catch (e) {
      push("error", e instanceof ApiError ? e.message : "Action failed");
    } finally {
      setBusyOrder(null);
    }
  }

  if (loading) {
    return (
      <FeedbackState
        kind="loading"
        title="Loading your deliveries"
        description="Fetching your profile and assigned orders."
      />
    );
  }

  const active = orders.filter((o) => ["ASSIGNED", "ACCEPTED", "PICKED_UP"].includes(o.status));
  const done = orders.filter((o) => !["ASSIGNED", "ACCEPTED", "PICKED_UP"].includes(o.status));

  return (
    <div className="space-y-7">
      <PageHeading
        eyebrow="Agent workspace"
        title="My deliveries"
        description="Your assigned orders, delivery steps, and availability."
        action={
          <button
            onClick={toggleAvailability}
            disabled={!profile}
            className={`inline-flex items-center gap-2 rounded-xl border px-4 py-2.5 text-xs font-semibold transition ${
              profile?.is_available
                ? "border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
            } disabled:cursor-not-allowed disabled:opacity-50`}
            aria-label={`Set availability ${profile?.is_available ? "offline" : "online"}`}
          >
            <span className={`h-2 w-2 rounded-full ${profile?.is_available ? "bg-emerald-500" : "bg-slate-400"}`} />
            {profile?.is_available ? "Available" : "Offline"} · Change
          </button>
        }
      />

      <section className="grid gap-3 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Active deliveries</p>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">{active.length}</p>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Capacity</p>
          <p className="mt-2 text-2xl font-semibold tabular-nums text-slate-900">
            {active.length} <span className="text-base font-medium text-slate-400">/ {profile?.max_active ?? "—"}</span>
          </p>
        </div>
        <div className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Availability</p>
          <p className={`mt-2 text-lg font-semibold ${profile?.is_available ? "text-emerald-700" : "text-slate-600"}`}>
            {profile?.is_available ? "Available for work" : "Currently offline"}
          </p>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-end justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900">Active deliveries</h2>
            <p className="mt-1 text-xs text-slate-500">Orders that still need your attention</p>
          </div>
          <span className="rounded-full bg-orange-50 px-3 py-1 text-[11px] font-semibold text-orange-700">{active.length}</span>
        </div>
        {active.length === 0 && (
          <FeedbackState
            kind="empty"
            title="No active deliveries"
            description="New assignments will appear here when they are sent to you."
          />
        )}
        {active.map((o) => (
          <OrderCard key={o.id} order={o} busy={busyOrder === o.id} act={act} />
        ))}
      </section>

      <section className="space-y-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Other orders</h2>
          <p className="mt-1 text-xs text-slate-500">Orders outside your active queue</p>
        </div>
        {done.length === 0 && (
          <FeedbackState
            kind="empty"
            title="No other orders"
            description="Completed or closed orders will appear here when available."
          />
        )}
        {done.map((o) => (
          <OrderCard key={o.id} order={o} busy={busyOrder === o.id} act={act} />
        ))}
      </section>

      <Toasts toasts={toasts} onDismiss={remove} />
    </div>
  );
}

function OrderCard({
  order,
  busy,
  act,
}: {
  order: Order;
  busy: boolean;
  act: (id: number, path: string, msg: string, body?: unknown) => void;
}) {
  const btn =
    "rounded-xl px-3.5 py-2 text-xs font-semibold transition disabled:cursor-not-allowed disabled:opacity-50";
  return (
    <article className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_3px_14px_rgba(15,23,42,0.035)]">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">Order #{order.id}</p>
          <p className="mt-1 text-sm font-semibold text-slate-900">{order.customer_name}</p>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-slate-500">
            <Icon name="phone" size={13} /> {order.customer_phone}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <PriorityBadge priority={order.priority} />
          <StatusBadge status={order.status} />
        </div>
      </div>

      <div className="mt-4 grid gap-3 rounded-xl bg-slate-50 p-3 sm:grid-cols-2">
        <p className="flex items-start gap-2 text-xs leading-5 text-slate-600">
          <Icon name="pin" size={15} className="mt-0.5 shrink-0 text-orange-600" />
          <span><span className="block text-[10px] font-semibold uppercase tracking-wide text-slate-400">Pickup</span>{order.pickup_address}</span>
        </p>
        <p className="flex items-start gap-2 text-xs leading-5 text-slate-600">
          <Icon name="pin" size={15} className="mt-0.5 shrink-0 text-slate-400" />
          <span><span className="block text-[10px] font-semibold uppercase tracking-wide text-slate-400">Delivery</span>{order.delivery_address}</span>
        </p>
      </div>
      <p className="mt-3 flex items-center gap-1.5 text-xs text-slate-500">
        <Icon name="calendar" size={14} /> Expected {formatDateTime(order.expected_at)}
      </p>

      {/* Only valid next steps per status (§6 transitions) */}
      <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
        {order.status === "ASSIGNED" && (
          <>
            <button
              onClick={() => act(order.id, "accept", `Order #${order.id} accepted`)}
              disabled={busy}
              className={`${btn} bg-orange-500 text-white hover:bg-orange-600`}
            >
              Accept
            </button>
            <button
              onClick={() => act(order.id, "reject", `Order #${order.id} rejected — returned to pool`)}
              disabled={busy}
              className={`${btn} border border-slate-200 bg-white text-slate-700 hover:bg-slate-50`}
            >
              Reject
            </button>
          </>
        )}
        {order.status === "ACCEPTED" && (
          <button
            onClick={() => act(order.id, "status", `Order #${order.id} picked up`, { status: "PICKED_UP" })}
            disabled={busy}
            className={`${btn} bg-orange-500 text-white hover:bg-orange-600`}
          >
            Picked up
          </button>
        )}
        {order.status === "PICKED_UP" && (
          <>
            <button
              onClick={() => act(order.id, "status", `Order #${order.id} delivered 🎉`, { status: "DELIVERED" })}
              disabled={busy}
              className={`${btn} bg-emerald-600 text-white hover:bg-emerald-700`}
            >
              Delivered
            </button>
            <button
              onClick={() => act(order.id, "status", `Order #${order.id} marked failed`, { status: "DELIVERY_FAILED" })}
              disabled={busy}
              className={`${btn} border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100`}
            >
              Delivery failed
            </button>
          </>
        )}
      </div>
    </article>
  );
}
