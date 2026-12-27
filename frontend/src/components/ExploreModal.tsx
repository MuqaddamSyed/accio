"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { X, Star, Clock, ShieldAlert, Plus, Store } from "lucide-react";
import { fetchRestaurantMenuApi, searchRestaurantsApi } from "@/lib/api";
import type { RestaurantSummary } from "@/lib/types";

interface ExploreModalProps {
  open: boolean;
  onClose: () => void;
  token: string | null;
  city: string;
  onAddDish: (dishId: string) => Promise<void>;
}

export function ExploreModal({ open, onClose, token, city, onAddDish }: ExploreModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [selectedRest, setSelectedRest] = useState<RestaurantSummary | null>(null);
  const [dishes, setDishes] = useState<
    Array<{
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
    }>
  >([]);
  const [query, setQuery] = useState("");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  }, [open]);

  useEffect(() => {
    if (!open || !token) return;
    searchRestaurantsApi(token, { city, query, limit: 20 })
      .then((res) => setRestaurants(res.restaurants))
      .catch((e) => setErr(e.message));
  }, [open, token, city, query]);

  const openMenu = async (r: RestaurantSummary) => {
    if (!token) return;
    setSelectedRest(r);
    setErr(null);
    try {
      const res = await fetchRestaurantMenuApi(token, r.id);
      setDishes(res.dishes);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to load menu");
    }
  };

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: "any" } as Record<string, string>)}
      aria-labelledby={titleId}
      onClose={onClose}
      className="m-auto h-[82vh] w-full max-w-4xl rounded-2xl border border-slate-200 bg-white p-0 shadow-2xl"
    >
      <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
        <div className="flex items-center gap-2">
          <Store className="h-5 w-5 text-orange-600" aria-hidden="true" />
          <h1 id={titleId} className="text-lg font-semibold text-slate-900">
            Explore {city} Restaurants &amp; Guardrail-Checked Menus
          </h1>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close explore modal"
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="grid h-[calc(82vh-65px)] md:grid-cols-12">
        <div className="overflow-y-auto border-r border-slate-100 p-4 md:col-span-5">
          <input
            type="search"
            aria-label="Filter restaurants or dishes"
            placeholder="Search cuisine, dish, or restaurant..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className="mb-3 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
          />
          <ul className="space-y-2">
            {restaurants.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  onClick={() => openMenu(r)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    selectedRest?.id === r.id
                      ? "border-orange-400 bg-orange-50/70"
                      : "border-slate-200 hover:border-orange-200 hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-900">{r.name}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        r.is_open ? "bg-emerald-100 text-emerald-700" : "bg-slate-200 text-slate-600"
                      }`}
                    >
                      {r.is_open ? "Open" : "Closed"}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-3 text-xs text-slate-600">
                    <span>{r.cuisine}</span>
                    <span className="inline-flex items-center gap-0.5">
                      <Star className="h-3 w-3 fill-amber-400 text-amber-400" aria-hidden="true" /> {r.rating}
                    </span>
                    <span className="inline-flex items-center gap-0.5">
                      <Clock className="h-3 w-3" aria-hidden="true" /> {r.eta_minutes}m
                    </span>
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div className="overflow-y-auto p-5 md:col-span-7">
          {err && (
            <div role="alert" className="mb-3 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
              {err}
            </div>
          )}
          {!selectedRest ? (
            <div className="flex h-full items-center justify-center text-sm text-slate-500">
              Select a restaurant on the left to inspect its menu and dietary safety checks.
            </div>
          ) : (
            <div>
              <div className="mb-4 border-b border-slate-100 pb-3">
                <h2 className="text-base font-bold text-slate-900">{selectedRest.name}</h2>
                <p className="mt-0.5 text-xs text-slate-500">{selectedRest.description}</p>
              </div>
              <ul className="space-y-2.5">
                {dishes.map((d) => (
                  <li
                    key={d.id}
                    className={`flex items-center justify-between gap-3 rounded-xl border p-3 ${
                      d.safe_for_user ? "border-slate-200 bg-white" : "border-red-100 bg-red-50/40 opacity-80"
                    }`}
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-semibold text-slate-900">{d.name}</span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                          {d.id}
                        </span>
                        {d.jain_friendly && (
                          <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700">
                            Jain
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 text-xs text-slate-600">
                        ₹{d.price} · {d.veg_type} · Spice {d.spice_level}/5 · {d.eta_minutes}m
                        {d.allergens.length > 0 ? ` · Allergens: ${d.allergens.join(", ")}` : ""}
                      </div>
                      {!d.safe_for_user && d.blocked_reason && (
                        <div className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-red-700">
                          <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" /> {d.blocked_reason}
                        </div>
                      )}
                    </div>
                    <button
                      type="button"
                      disabled={!d.safe_for_user || !selectedRest.is_open}
                      onClick={async () => {
                        try {
                          await onAddDish(d.id);
                        } catch (e) {
                          setErr(e instanceof Error ? e.message : "Blocked");
                        }
                      }}
                      className="inline-flex shrink-0 items-center gap-1 rounded-xl bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-700 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500"
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" /> Add
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>
    </dialog>
  );
}
