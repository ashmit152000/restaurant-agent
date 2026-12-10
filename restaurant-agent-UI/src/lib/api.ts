// Typed client for the OCTIVIA FastAPI backend.

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000").replace(/\/$/, "");

export type Option = { id: string; label: string };

export type OrderView = {
  dish_name: string | null;
  required_qty: number | null;
  available_qty: number | null;
  unit_price: number | null;
  total_price: number | null;
  menu_item_id: string | null;
};

export type MenuCard = {
  id: string;
  name: string;
  category: string;
  price: number;
  veg: boolean;
  available_qty: number;
};

export type QuantityPrompt = {
  menu_item_id: string;
  dish_name: string;
  max_qty: number;
  unit_price: number;
};

/** Message that tells the backend a dish was tapped on a menu card. */
export const selectDish = (id: string) => `select_dish:${id}`;
/** Message that orders a dish with the quantity chosen in the picker. */
export const orderDish = (id: string, qty: number) => `order_dish:${id}:${qty}`;

export type Turn = {
  session_id: string;
  reply: string;
  replies: string[];
  status: string | null;
  awaiting_input: "order" | "decision" | null;
  options: Option[];
  order: OrderView | null;
  menu_items: MenuCard[];
  quantity_prompt: QuantityPrompt | null;
  session_ended: boolean;
  redirect_to_home: boolean;
};

export type MenuItem = {
  id: string;
  name: string;
  category: string;
  price: number;
  available_qty: number;
  veg: boolean;
  description: string;
  aliases: string[];
};

export type Menu = { restaurant: string; currency: string; items: MenuItem[] };

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(`Can't reach the kitchen at ${API_URL}. Is the backend running?`, 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail), res.status);
  }
  return res.json() as Promise<T>;
}

export const api = {
  menu: () => request<Menu>("/menu"),
  startSession: (message?: string) =>
    request<Turn>("/sessions", { method: "POST", body: JSON.stringify(message ? { message } : {}) }),
  send: (sessionId: string, message: string) =>
    request<Turn>(`/sessions/${sessionId}/messages`, { method: "POST", body: JSON.stringify({ message }) }),
};
