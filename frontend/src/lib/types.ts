// Shared TypeScript types mirroring the backend Pydantic schemas.

export type Role = "admin" | "business" | "agent";

export type Priority = "NORMAL" | "HIGH" | "URGENT";

export type OrderStatus =
  | "PENDING"
  | "ASSIGNED"
  | "ACCEPTED"
  | "PICKED_UP"
  | "DELIVERED"
  | "CANCELLED"
  | "DELIVERY_FAILED";

export interface User {
  id: number;
  email: string;
  name: string;
  role: Role;
}

export interface Order {
  id: number;
  business_id: number;
  agent_id: number | null;
  customer_name: string;
  customer_phone: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  delivery_address: string;
  delivery_lat: number;
  delivery_lng: number;
  expected_at: string; // ISO datetime string
  priority: Priority;
  status: OrderStatus;
  created_at: string;
  updated_at: string;
}

export interface StatusHistoryEntry {
  id: number;
  from_status: OrderStatus | null;
  to_status: OrderStatus;
  changed_by: number;
  note: string | null;
  changed_at: string;
}

export interface OrderDetail extends Order {
  rejected_agent_ids: number[];
  history: StatusHistoryEntry[];
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface AgentInfo {
  user_id: number;
  name: string;
  email: string;
  lat: number;
  lng: number;
  is_available: boolean;
  max_active: number;
  active_orders: number;
}

// What GET /admin/agents (workload_per_agent) actually returns — no coords.
export interface AgentWorkload {
  agent_id: number;
  name: string;
  email: string;
  is_available: boolean;
  active_orders: number;
  max_active: number;
}

export interface PendingAction {
  id: number;
  type: "REASSIGN" | "CHANGE_PRIORITY";
  params: Record<string, unknown>;
  status: "PENDING" | "CONFIRMED" | "CANCELLED" | "FAILED" | "EXPIRED";
  result: string | null;
  created_at: string;
  expires_at: string;
}
