"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Users, Plus, ArrowLeft, CheckCircle2, Sparkles } from "lucide-react";
import { addGroupItemApi, fetchGroupOrderApi, fetchRestaurantMenuApi, createDemoToken } from "@/lib/api";
import type { GroupOrderState } from "@/lib/types";

export default function GroupOrderPage() {
  const params = useParams<{ code: string }>();
  const code = String(params.code || "").toUpperCase();

  const [group, setGroup] = useState<GroupOrderState | null>(null);
  const [name, setName] = useState("Friend");
  const [selectedRestId, setSelectedRestId] = useState<string>("");
  const [dishes, setDishes] = useState<
    Array<{ id: string; name: string; price: number; veg_type: string; spice_level: number }>
  >([]);
  const [error, setError] = useState<string | null>(null);
  const [addedMsg, setAddedMsg] = useState<string | null>(null);

  const loadGroup = async () => {
    try {
      const data = await fetchGroupOrderApi(code);
      setGroup(data);
      if (data.menu_dishes && data.menu_dishes.length > 0) {
        setDishes(data.menu_dishes);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Group order not found");
    }
  };

  useEffect(() => {
    if (code) loadGroup();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [code]);

  const loadRestaurantDishes = async (restId: string) => {
    setSelectedRestId(restId);
    try {
      const demo = await createDemoToken({
        diet: "nonveg",
        allergens: [],
        city: group?.city || "Bengaluru",
        budget: 1000,
      });
      const menu = await fetchRestaurantMenuApi(demo.token, restId);
      setDishes(menu.dishes);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load menu");
    }
  };

  const handleAdd = async (dishId: string) => {
    setError(null);
    setAddedMsg(null);
    try {
      const updated = await addGroupItemApi(code, name.trim() || "Friend", dishId, 1);
      setGroup(updated);
      setAddedMsg("Added to group cart!");
      await loadGroup();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add item");
    }
  };

  return (
    <div className="min-h-screen bg-[#fffaf5] px-4 py-8">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-sm font-semibold text-orange-700 hover:underline"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" /> Back to Twiggy Genie
          </Link>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-orange-100 px-3 py-1 text-xs font-semibold text-orange-800">
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> Group Link: {code}
          </span>
        </div>

        {error && (
          <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}
        {addedMsg && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> {addedMsg}
          </div>
        )}

        {group && (
          <div className="grid gap-6 md:grid-cols-12">
            <div className="space-y-4 rounded-2xl border border-orange-100 bg-white p-5 shadow-xs md:col-span-7">
              <div className="flex items-center gap-2">
                <Users className="h-5 w-5 text-orange-600" aria-hidden="true" />
                <h1 className="text-lg font-bold text-slate-900">
                  {group.host_name}&apos;s Group Order ({group.city})
                </h1>
              </div>

              <div>
                <label htmlFor="friend-name" className="mb-1 block text-xs font-medium text-slate-700">
                  Your Name
                </label>
                <input
                  id="friend-name"
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>

              {!group.restaurant && group.suggested_restaurants && (
                <div>
                  <h2 className="mb-2 text-sm font-semibold text-slate-800">
                    Pick a restaurant to start the group cart:
                  </h2>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {group.suggested_restaurants.map((r) => (
                      <button
                        key={r.id}
                        type="button"
                        onClick={() => loadRestaurantDishes(r.id)}
                        className={`rounded-xl border p-3 text-left text-xs transition ${
                          selectedRestId === r.id
                            ? "border-orange-500 bg-orange-50"
                            : "border-slate-200 hover:border-orange-300"
                        }`}
                      >
                        <div className="font-semibold text-slate-900">{r.name}</div>
                        <div className="text-slate-500">
                          {r.cuisine} · ★ {r.rating}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {group.restaurant && (
                <div className="rounded-xl bg-orange-50 p-3 text-xs text-orange-950">
                  Ordering from <strong>{group.restaurant.name}</strong> ({group.restaurant.cuisine})
                </div>
              )}

              {dishes.length > 0 && (
                <ul className="space-y-2">
                  {dishes.map((d) => (
                    <li
                      key={d.id}
                      className="flex items-center justify-between rounded-xl border border-slate-200 p-3"
                    >
                      <div>
                        <div className="text-sm font-semibold text-slate-900">{d.name}</div>
                        <div className="text-xs text-slate-500">
                          ₹{d.price} · {d.veg_type} · Spice {d.spice_level}/5
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleAdd(d.id)}
                        className="inline-flex items-center gap-1 rounded-xl bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-700"
                      >
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" /> Add
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs md:col-span-5">
              <h2 className="text-base font-bold text-slate-900">Shared Cart ({group.items.length})</h2>
              {group.items.length === 0 ? (
                <p className="mt-3 text-sm text-slate-500">No items added yet.</p>
              ) : (
                <ul className="mt-3 divide-y divide-slate-100 text-sm">
                  {group.items.map((it) => (
                    <li key={it.id} className="flex items-center justify-between py-2">
                      <div>
                        <div className="font-medium text-slate-900">
                          {it.quantity}x {it.name}
                        </div>
                        <div className="text-xs text-slate-500">Added by {it.contributor_name}</div>
                      </div>
                      <span className="font-semibold">₹{it.unit_price * it.quantity}</span>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-4 flex items-center justify-between border-t border-slate-100 pt-3 font-bold text-slate-900">
                <span>Group Subtotal</span>
                <span>₹{group.subtotal}</span>
              </div>
              <p className="mt-2 text-xs text-slate-500">
                The host can click &ldquo;Sync to Cart&rdquo; on Twiggy Genie to review and place the order.
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
