// Клієнт REST API PrintHub
export type OrderStatus =
  | "draft" | "quoted" | "paid" | "queued" | "printing" | "quality_check"
  | "shipped" | "completed" | "cancelled" | "refunded" | "dispute";

export interface Quote {
  mass_g: string; print_hours: string; material_cost: string; machine_cost: string;
  post_cost: string; setup_cost: string; risk_cost: string; maker_price: string;
  platform_fee: string; discount: string; client_price: string;
}
export interface OrderItem {
  id: number; file_name: string; material: number; color: string; layer_height: number;
  infill: number; quantity: number; size_x: number; size_y: number; size_z: number;
  volume_mm3: number; watertight: boolean; quote: Partial<Quote>; price: string;
}
export interface Order { id: string; status: OrderStatus; total: string; created_at: string; urgent: boolean; items: OrderItem[]; }
export interface Material { id: number; code: string; name: string; technology: "FDM" | "SLA"; price_per_kg: string; colors: string[]; }
export interface LayoutItem { id: string; x: number; y: number; w: number; d: number; rot: boolean; order?: string; }
export interface Batch {
  id: number; printer: number; material: number; utilization: number; est_hours: number;
  planned_start: string; planned_end: string; status: "planned" | "printing" | "done" | "failed";
  layout: { W: number; D: number; items: LayoutItem[] };
}

const BASE = (import.meta as any).env?.VITE_API_URL ?? "/api";
let token: string | null = null;
export const setToken = (t: string | null) => { token = t; };

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (!(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw Object.assign(new Error(err.detail ?? "Помилка запиту"), { status: res.status, body: err });
  }
  return res.json();
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access: string; refresh: string }>("/auth/token/", { method: "POST", body: JSON.stringify({ username, password }) }),
  materials: () => request<{ results: Material[] }>("/materials/"),
  orders: () => request<{ results: Order[] }>("/orders/"),
  createOrder: (urgent = false) => request<Order>("/orders/", { method: "POST", body: JSON.stringify({ urgent }) }),
  addItem: (orderId: string, form: FormData) => request<OrderItem>(`/orders/${orderId}/items/`, { method: "POST", body: form }),
  quote: (orderId: string) => request<{ total: string; order: Order }>(`/orders/${orderId}/quote/`, { method: "POST" }),
  checkout: (orderId: string) => request<{ data: string; signature: string }>(`/orders/${orderId}/checkout/`, { method: "POST" }),
  confirm: (orderId: string) => request<Order>(`/orders/${orderId}/confirm/`, { method: "POST" }),
  batches: () => request<{ results: Batch[] }>("/maker/batches/"),
  batchAction: (id: number, action: "start" | "done" | "failed") => request<Batch>(`/maker/batches/${id}/${action}/`, { method: "POST" }),
};
