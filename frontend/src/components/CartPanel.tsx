"use client";

import React from "react";
import {
  ShoppingBag,
  Clock,
  MapPin,
  Plus,
  Minus,
  Trash2,
  CheckCircle,
  AlertTriangle,
  Truck,
  Users,
  Copy,
  RefreshCw,
  XCircle,
} from "lucide-react";
import type { CartState, GroupOrderState, OrderPreview, OrderState } from "@/lib/types";

const ORDER_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"] as const;

interface CartPanelProps {
  cart: CartState | null;
  preview: OrderPreview | null;
  activeOrder: OrderState | null;
  groupOrder: GroupOrderState | null;
  busy: boolean;
  onUpdateQty: (dishId: string, qty: number) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
  onConfirmOrder: (confirmationId: string, highValueConfirmed: boolean) => void;
  onCancelOrder: (orderId: string) => void;
  onTickSimulator: () => void;
  onCreateGroupOrder: () => void;
  onSyncGroupOrder: (code: string) => void;
}

export function CartPanel({
  cart,
  preview,
  activeOrder,
  groupOrder,
  busy,
  onUpdateQty,
  onClearCart,
  onPreviewOrder,
  onConfirmOrder,
  onCancelOrder,
  onTickSimulator,
  onCreateGroupOrder,
  onSyncGroupOrder,
}: CartPanelProps) {
  const [highValueAck, setHighValueAck] = React.useState(false);
  const [copied, setCopied] = React.useState(false);

  React.useEffect(() => {
    setHighValueAck(false);
  }, [preview?.confirmation_id]);

  const groupUrl =
    typeof window !== "undefined" && groupOrder
      ? `${window.location.origin}/group/${groupOrder.code}`
      : "";

  const copyGroupLink = async () => {
    if (!groupUrl) return;
    await navigator.clipboard.writeText(groupUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <aside aria-label="Live Cart and Order Tracker" className="flex h-full flex-col gap-4">
      {/* Live Cart Card */}
      <section className="rounded-2xl border border-orange-100 bg-white p-4 shadow-xs">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div className="flex items-center gap-2">
            <ShoppingBag className="h-5 w-5 text-orange-600" aria-hidden="true" />
            <h2 className="font-semibold text-slate-900">Live Cart</h2>
            {cart && cart.item_count > 0 && (
              <span className="rounded-full bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-700">
                {cart.item_count}
              </span>
            )}
          </div>
          {cart && cart.items.length > 0 && (
            <button
              type="button"
              onClick={onClearCart}
              disabled={busy}
              className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 hover:bg-red-50 hover:text-red-600"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" /> Clear
            </button>
          )}
        </div>

        {!cart || cart.items.length === 0 ? (
          <div className="py-6 text-center text-sm text-slate-500">
            Your cart is empty. Ask Genie for something tasty or start a group order!
          </div>
        ) : (
          <div className="mt-3 space-y-3">
            {cart.restaurant && (
              <div className="rounded-xl bg-orange-50/70 px-3 py-2 text-xs">
                <div className="font-semibold text-slate-900">{cart.restaurant.name}</div>
                <div className="mt-0.5 flex flex-wrap items-center gap-3 text-slate-600">
                  <span>{cart.restaurant.cuisine}</span>
                  {cart.eta_minutes && (
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3 text-orange-600" aria-hidden="true" /> {cart.eta_minutes} min ETA
                    </span>
                  )}
                </div>
              </div>
            )}

            <ul className="divide-y divide-slate-100">
              {cart.items.map((item) => (
                <li key={item.cart_item_id} className="flex items-center justify-between gap-2 py-2.5">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
                          item.veg_type === "veg"
                            ? "bg-emerald-600"
                            : item.veg_type === "egg"
                            ? "bg-amber-500"
                            : "bg-red-600"
                        }`}
                        title={item.veg_type}
                      />
                      <span className="truncate text-sm font-medium text-slate-900">{item.name}</span>
                    </div>
                    <div className="mt-0.5 text-xs text-slate-500">
                      ₹{item.unit_price} each
                      {item.jain_friendly ? " · Jain" : ""}
                      {item.added_by && item.added_by !== "You" ? ` · by ${item.added_by}` : ""}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50">
                      <button
                        type="button"
                        aria-label={`Decrease quantity of ${item.name}`}
                        onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                        disabled={busy}
                        className="p-1.5 text-slate-600 hover:text-orange-600"
                      >
                        <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                      <span className="min-w-6 text-center text-xs font-semibold">{item.quantity}</span>
                      <button
                        type="button"
                        aria-label={`Increase quantity of ${item.name}`}
                        onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                        disabled={busy}
                        className="p-1.5 text-slate-600 hover:text-orange-600"
                      >
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                    <span className="w-14 text-right text-sm font-semibold text-slate-900">
                      ₹{item.line_total}
                    </span>
                  </div>
                </li>
              ))}
            </ul>

            <div className="space-y-1.5 border-t border-slate-100 pt-3 text-xs text-slate-600">
              <div className="flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                <span className="truncate">{cart.delivery_address}</span>
              </div>
              <div className="flex items-center justify-between text-sm font-bold text-slate-900">
                <span>Total</span>
                <span>₹{cart.subtotal}</span>
              </div>
            </div>

            {cart.exceeds_high_value_threshold && (
              <div className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
                <span>High-value order (&gt; ₹2,000). Double confirmation is required before placing.</span>
              </div>
            )}

            {!preview ? (
              <button
                type="button"
                onClick={onPreviewOrder}
                disabled={busy}
                className="w-full rounded-xl bg-slate-900 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
              >
                Preview Order &amp; Get Confirmation ID
              </button>
            ) : (
              <div className="space-y-2.5 rounded-xl border border-orange-200 bg-orange-50/80 p-3">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-orange-900">Ready to Confirm</span>
                  <code className="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] text-orange-700">
                    {preview.confirmation_id}
                  </code>
                </div>
                {preview.requires_high_value_confirmation && (
                  <label className="flex cursor-pointer items-start gap-2 rounded-lg bg-amber-100/80 p-2 text-xs text-amber-950">
                    <input
                      type="checkbox"
                      checked={highValueAck}
                      onChange={(e) => setHighValueAck(e.target.checked)}
                      className="mt-0.5 accent-orange-600"
                    />
                    <span>I confirm placing this high-value order of ₹{preview.total_amount} (&gt; ₹2,000).</span>
                  </label>
                )}
                <button
                  type="button"
                  disabled={busy || (preview.requires_high_value_confirmation && !highValueAck)}
                  onClick={() => onConfirmOrder(preview.confirmation_id, highValueAck)}
                  className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-orange-600 py-2.5 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
                >
                  <CheckCircle className="h-4 w-4" aria-hidden="true" /> Place Order (₹{preview.total_amount})
                </button>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Group Order Card */}
      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Users className="h-4 w-4 text-orange-600" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-slate-900">Group Order</h2>
          </div>
          {!groupOrder && (
            <button
              type="button"
              onClick={onCreateGroupOrder}
              disabled={busy}
              className="rounded-lg bg-orange-50 px-2.5 py-1 text-xs font-semibold text-orange-700 hover:bg-orange-100"
            >
              + Share Link
            </button>
          )}
        </div>
        {groupOrder ? (
          <div className="mt-2.5 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2 rounded-lg bg-slate-50 p-2">
              <span className="truncate font-mono text-slate-700">{groupUrl}</span>
              <button
                type="button"
                onClick={copyGroupLink}
                className="inline-flex shrink-0 items-center gap-1 rounded-md bg-white px-2 py-1 font-medium text-slate-700 shadow-xs hover:text-orange-600"
              >
                <Copy className="h-3 w-3" aria-hidden="true" /> {copied ? "Copied!" : "Copy"}
              </button>
            </div>
            <div className="flex items-center justify-between text-slate-600">
              <span>{groupOrder.items.length} friend items · ₹{groupOrder.subtotal}</span>
              <button
                type="button"
                onClick={() => onSyncGroupOrder(groupOrder.code)}
                disabled={busy}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 font-medium text-white hover:bg-slate-800"
              >
                <RefreshCw className="h-3 w-3" aria-hidden="true" /> Sync to Cart
              </button>
            </div>
          </div>
        ) : (
          <p className="mt-1.5 text-xs text-slate-500">
            Invite friends to add dishes from a shared link, then sync safely with your guardrails.
          </p>
        )}
      </section>

      {/* Live Order Tracker Card (G3) */}
      {activeOrder && (
        <section className="rounded-2xl border border-emerald-200 bg-white p-4 shadow-xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Truck className="h-5 w-5 text-emerald-600" aria-hidden="true" />
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Live Order {activeOrder.order_id}
                </h2>
                <p className="text-xs text-slate-500">{activeOrder.restaurant_name}</p>
              </div>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                activeOrder.status === "CANCELLED"
                  ? "bg-red-100 text-red-700"
                  : activeOrder.status === "DELIVERED"
                  ? "bg-emerald-100 text-emerald-800"
                  : "bg-orange-100 text-orange-800"
              }`}
            >
              {activeOrder.status.replace(/_/g, " ")}
            </span>
          </div>

          {activeOrder.status !== "CANCELLED" && (
            <ol className="mt-3 space-y-1.5">
              {ORDER_STEPS.map((step, idx) => {
                const currentIdx = ORDER_STEPS.indexOf(
                  activeOrder.status as (typeof ORDER_STEPS)[number]
                );
                const done = idx <= currentIdx;
                return (
                  <li key={step} className="flex items-center gap-2 text-xs">
                    <span
                      className={`h-2.5 w-2.5 rounded-full ${
                        done ? "bg-emerald-500" : "bg-slate-200"
                      }`}
                    />
                    <span className={done ? "font-medium text-slate-900" : "text-slate-400"}>
                      {step.replace(/_/g, " ")}
                    </span>
                  </li>
                );
              })}
            </ol>
          )}

          <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-2.5 text-xs">
            <span className="font-medium text-slate-600">
              ₹{activeOrder.total_amount} ·{" "}
              {activeOrder.status === "DELIVERED"
                ? "Delivered"
                : activeOrder.status === "CANCELLED"
                ? "Cancelled"
                : `ETA ${activeOrder.eta_minutes} min`}
            </span>
            <div className="flex gap-1.5">
              {activeOrder.status !== "DELIVERED" && activeOrder.status !== "CANCELLED" && (
                <button
                  type="button"
                  onClick={onTickSimulator}
                  className="rounded-lg border border-slate-200 px-2 py-1 font-medium text-slate-700 hover:bg-slate-50"
                >
                  Advance Step
                </button>
              )}
              {["PLACED", "ACCEPTED", "PREPARING"].includes(activeOrder.status) && (
                <button
                  type="button"
                  onClick={() => onCancelOrder(activeOrder.order_id)}
                  className="inline-flex items-center gap-1 rounded-lg border border-red-200 px-2 py-1 font-medium text-red-600 hover:bg-red-50"
                >
                  <XCircle className="h-3.5 w-3.5" aria-hidden="true" /> Cancel
                </button>
              )}
            </div>
          </div>
        </section>
      )}
    </aside>
  );
}
