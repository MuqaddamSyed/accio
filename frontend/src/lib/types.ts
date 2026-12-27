export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  city: string;
  address: string;
  lat: number;
  lng: number;
  diet: DietType;
  allergens: string[];
  budget: number;
  preferences: {
    favorite_cuisines?: string[];
    order_count?: number;
    last_restaurant_id?: string;
    last_restaurant_name?: string;
    past_restaurants?: Record<string, { name: string; count: number }>;
  };
}

export interface CartItem {
  cart_item_id: string;
  dish_id: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  added_by: string;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  eta_minutes: number;
  matching_safe_dishes?: Array<{
    id: string;
    name: string;
    price: number;
    veg_type: string;
    jain_friendly: boolean;
    spice_level: number;
    allergens: string[];
    eta_minutes: number;
    rating: number;
  }>;
}

export interface CartState {
  user_id: string;
  restaurant: RestaurantSummary | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  eta_minutes: number | null;
  delivery_address: string;
  exceeds_high_value_threshold: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at?: string;
  restaurant?: RestaurantSummary;
  items?: CartItem[];
  total_amount: number;
  delivery_address: string;
  eta_minutes: number;
  requires_high_value_confirmation: boolean;
  budget_warning?: boolean;
  message?: string;
}

export interface OrderState {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  items: CartItem[];
  total_amount: number;
  delivery_address: string;
  eta_minutes: number;
  status: "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
  confirmation_id: string;
  status_history: Array<{ status: string; timestamp: string; note: string }>;
  created_at?: string;
  updated_at?: string;
}

export interface ToolTraceItem {
  tool: string;
  arguments: Record<string, unknown>;
  result?: Record<string, unknown>;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls?: ToolTraceItem[];
  streaming?: boolean;
}

export interface GroupOrderState {
  code: string;
  host_name: string;
  city: string;
  status: string;
  order_id?: string | null;
  restaurant: {
    id: string;
    name: string;
    cuisine: string;
    is_open: boolean;
    description: string;
  } | null;
  items: Array<{
    id: string;
    contributor_name: string;
    dish_id: string;
    name: string;
    veg_type: string;
    unit_price: number;
    quantity: number;
  }>;
  subtotal: number;
  menu_dishes?: Array<{
    id: string;
    name: string;
    price: number;
    veg_type: string;
    jain_friendly: boolean;
    spice_level: number;
    allergens: string[];
    rating: number;
  }>;
  suggested_restaurants?: Array<{
    id: string;
    name: string;
    cuisine: string;
    rating: number;
  }>;
}
