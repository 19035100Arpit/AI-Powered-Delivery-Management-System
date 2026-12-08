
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

  const load = useCallback(async () => {
    try {
      const [p, o] = await Promise.all([
        apiGet<Profile>("/agent/me"),
        apiGet<Order[]>("/agent/orders"),
      ]);
      setProfile(p);
      setOrders(o);
    } catch (e) {
      push("error", e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [push]);

  useEffect(() => { load(); }, [load]);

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

  if (loading) return <p className="text-sm text-gray-500">Loading…</p>;

  const active = orders.filter((o) => ["ASSIGNED", "ACCEPTED", "PICKED_UP"].includes(o.status));
  const done = orders.filter((o) => !["ASSIGNED", "ACCEPTED", "PICKED_UP"].includes(o.status));

  return (
    <div className="space-y-6">
      {/* Header: availability toggle */}
      <div className="flex items-center justify-between rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
        <div>
          <h1 className="text-lg font-semibold">My deliveries</h1>
          <p className="text-sm text-gray-500">
            {active.length} active · capacity {profile?.max_active}
          </p>
        </div>
        <button
          onClick={toggleAvailability}
          className={`relative inline-flex h-8 w-16 items-center rounded-full transition-colors ${
            profile?.is_available ? "bg-green-500" : "bg-gray-300"
          }`}
          aria-label="Toggle availability"
        >
          <span
            className={`inline-block h-6 w-6 transform rounded-full bg-white shadow transition-transform ${
              profile?.is_available ? "translate-x-9" : "translate-x-1"
            }`}
          />
          <span className="absolute left-20 whitespace-nowrap text-sm text-gray-600">
            {profile?.is_available ? "Online" : "Offline"}
          </span>
        </button>
      </div>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500">Active</h2>
        {active.length === 0 && (
          <p className="rounded-lg border border-dashed border-gray-300 p-6 text-center text-sm text-gray-500">
            No active orders. New assignments appear here automatically.
          </p>
        )}
        {active.map((o) => (
          <OrderCard key={o.id} order={o} busy={busyOrder === o.id} act={act} />
        ))}
      </section>

      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-gray-500">Completed</h2>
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
    "rounded-lg px-3 py-1.5 text-sm font-medium disabled:opacity-50";
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-medium">
            #{order.id} · {order.customer_name}
          </p>
          <p className="text-xs text-gray-500">{order.customer_phone}</p>
        </div>
        <div className="flex gap-2">
          <PriorityBadge priority={order.priority} />
          <StatusBadge status={order.status} />
        </div>
      </div>
      <p className="mt-2 text-sm text-gray-600">
        {order.pickup_address} → {order.delivery_address}
      </p>
      <p className="text-xs text-gray-500">
        Expected: {new Date(order.expected_at + "Z").toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}
      </p>

      {/* Only valid next steps per status (§6 transitions) */}
      <div className="mt-3 flex flex-wrap gap-2">
        {order.status === "ASSIGNED" && (
          <>
            <button
              onClick={() => act(order.id, "accept", `Order #${order.id} accepted`)}
              disabled={busy}
              className={`${btn} bg-green-600 text-white hover:bg-green-700`}
            >
              Accept
            </button>
            <button
              onClick={() => act(order.id, "reject", `Order #${order.id} rejected — returned to pool`)}
              disabled={busy}
              className={`${btn} border border-gray-300 bg-white text-gray-700 hover:bg-gray-50`}
            >
              Reject
            </button>
          </>
        )}
        {order.status === "ACCEPTED" && (
          <button
            onClick={() => act(order.id, "status", `Order #${order.id} picked up`, { status: "PICKED_UP" })}
            disabled={busy}
            className={`${btn} bg-purple-600 text-white hover:bg-purple-700`}
          >
            Picked up
          </button>
        )}
        {order.status === "PICKED_UP" && (
          <>
            <button
              onClick={() => act(order.id, "status", `Order #${order.id} delivered 🎉`, { status: "DELIVERED" })}
              disabled={busy}
              className={`${btn} bg-green-600 text-white hover:bg-green-700`}
            >
              Delivered
            </button>
            <button
              onClick={() => act(order.id, "status", `Order #${order.id} marked failed`, { status: "DELIVERY_FAILED" })}
              disabled={busy}
              className={`${btn} bg-red-600 text-white hover:bg-red-700`}
            >
              Delivery failed
            </button>
          </>
        )}
      </div>
    </div>
  );
}
