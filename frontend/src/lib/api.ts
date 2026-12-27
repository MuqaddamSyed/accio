import type {
  CartState,
  DietType,
  GroupOrderState,
  OrderPreview,
  OrderState,
  RestaurantSummary,
  ToolTraceItem,
  UserProfile,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

async function apiFetch<T>(
  path: string,
  token: string | null,
  init: RequestInit = {}
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody.detail === "string") msg = errBody.detail;
      else if (errBody.detail?.message) msg = errBody.detail.message;
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return (await res.json()) as T;
}

export async function signup(payload: {
  email: string;
  password: string;
  name: string;
  city: string;
  address?: string;
  diet: DietType;
  allergens: string[];
  budget: number;
}): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/signup", null, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function login(payload: {
  email: string;
  password: string;
}): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/login", null, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createDemoToken(payload: {
  diet: DietType;
  allergens: string[];
  city: string;
  budget: number;
}): Promise<{ token: string; user_id: string; profile: UserProfile }> {
  return apiFetch("/api/eval/token", null, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchProfile(token: string): Promise<UserProfile> {
  return apiFetch("/api/profile", token);
}

export async function updateProfile(
  token: string,
  payload: Partial<Pick<UserProfile, "name" | "city" | "address" | "diet" | "allergens" | "budget">>
): Promise<UserProfile> {
  return apiFetch("/api/profile", token, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function fetchCart(token: string): Promise<CartState> {
  return apiFetch("/api/cart", token);
}

export async function addCartItem(
  token: string,
  dishId: string,
  quantity = 1,
  replaceCart = false
): Promise<CartState> {
  return apiFetch("/api/cart/items", token, {
    method: "POST",
    body: JSON.stringify({ dish_id: dishId, quantity, replace_cart: replaceCart }),
  });
}

export async function updateCartItemQty(
  token: string,
  dishId: string,
  quantity: number
): Promise<CartState> {
  return apiFetch(`/api/cart/items/${encodeURIComponent(dishId)}`, token, {
    method: "PATCH",
    body: JSON.stringify({ quantity }),
  });
}

export async function clearCartApi(token: string): Promise<CartState> {
  return apiFetch("/api/cart", token, { method: "DELETE" });
}

export async function previewOrderApi(token: string): Promise<OrderPreview> {
  return apiFetch("/api/orders/preview", token, { method: "POST" });
}

export async function placeOrderApi(
  token: string,
  confirmationId: string,
  highValueConfirmed = false
): Promise<OrderState> {
  return apiFetch("/api/orders", token, {
    method: "POST",
    body: JSON.stringify({
      confirmation_id: confirmationId,
      high_value_confirmed: highValueConfirmed,
    }),
  });
}

export async function fetchOrders(token: string): Promise<{ orders: OrderState[] }> {
  return apiFetch("/api/orders", token);
}

export async function cancelOrderApi(token: string, orderId: string): Promise<OrderState> {
  return apiFetch(`/api/orders/${encodeURIComponent(orderId)}/cancel`, token, {
    method: "POST",
  });
}

export async function tickSimulator(token: string): Promise<{ advanced: number; orders: OrderState[] }> {
  return apiFetch("/api/orders/simulator/tick", token, { method: "POST" });
}

export async function searchRestaurantsApi(
  token: string,
  params: Record<string, string | number | boolean | undefined>
): Promise<{ restaurants: RestaurantSummary[]; total_matches: number }> {
  const sp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== "") sp.set(k, String(v));
  });
  return apiFetch(`/api/restaurants?${sp.toString()}`, token);
}

export async function fetchRestaurantMenuApi(
  token: string,
  restaurantId: string
): Promise<{
  restaurant: RestaurantSummary;
  dishes: Array<{
    id: string;
    name: string;
    veg_type: string;
    jain_friendly: boolean;
    spice_level: number;
    allergens: string[];
    price: number;
    eta_minutes: number;
    rating: number;
    safe_for_user: boolean;
    blocked_reason?: string | null;
  }>;
}> {
  return apiFetch(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu`, token);
}

export async function createGroupOrderApi(
  token: string,
  restaurantId?: string
): Promise<GroupOrderState> {
  return apiFetch("/api/group", token, {
    method: "POST",
    body: JSON.stringify({ restaurant_id: restaurantId || null }),
  });
}

export async function fetchGroupOrderApi(code: string): Promise<GroupOrderState> {
  return apiFetch(`/api/group/${encodeURIComponent(code)}`, null);
}

export async function addGroupItemApi(
  code: string,
  contributorName: string,
  dishId: string,
  quantity = 1
): Promise<GroupOrderState> {
  return apiFetch(`/api/group/${encodeURIComponent(code)}/items`, null, {
    method: "POST",
    body: JSON.stringify({ contributor_name: contributorName, dish_id: dishId, quantity }),
  });
}

export async function syncGroupToCartApi(
  token: string,
  code: string
): Promise<{ cart: CartState; skipped: Array<{ dish: string; contributor: string; reason: string }> }> {
  return apiFetch(`/api/group/${encodeURIComponent(code)}/sync-to-cart`, token, {
    method: "POST",
  });
}

export interface ChatStreamCallbacks {
  onSession?: (sessionId: string) => void;
  onToolCall?: (tc: ToolTraceItem) => void;
  onToolResult?: (tool: string, result: Record<string, unknown>) => void;
  onToken?: (chunk: string) => void;
  onDone?: (payload: {
    session_id: string;
    reply: string;
    tool_calls: ToolTraceItem[];
    cart: CartState;
    pending_confirmation: OrderPreview | null;
    active_order: OrderState | null;
    mode?: string;
  }) => void;
}

export async function streamGenieChat(
  token: string,
  payload: {
    message: string;
    session_id?: string | null;
    confirmed_high_value?: boolean;
    weather_hint?: string;
    local_hour?: number;
  },
  callbacks: ChatStreamCallbacks
): Promise<void> {
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });

  if (!res.ok || !res.body) {
    throw new Error(`Chat stream failed (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const block of events) {
      for (const line of block.split("\n")) {
        if (!line.startsWith("data: ")) continue;
        const jsonStr = line.slice(6).trim();
        if (!jsonStr) continue;
        const evt = JSON.parse(jsonStr);
        if (evt.type === "session") callbacks.onSession?.(evt.session_id);
        else if (evt.type === "tool_call") callbacks.onToolCall?.({ tool: evt.tool, arguments: evt.arguments });
        else if (evt.type === "tool_result") callbacks.onToolResult?.(evt.tool, evt.result);
        else if (evt.type === "token") callbacks.onToken?.(evt.content);
        else if (evt.type === "done") callbacks.onDone?.(evt);
      }
    }
  }
}
