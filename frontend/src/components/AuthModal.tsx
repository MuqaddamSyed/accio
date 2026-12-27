"use client";

import React, { useEffect, useId, useRef, useState } from "react";
import { X, ShieldCheck, UserPlus, LogIn, Sparkles } from "lucide-react";
import { createDemoToken, login, signup, updateProfile } from "@/lib/api";
import type { DietType, UserProfile } from "@/lib/types";

const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  user: UserProfile | null;
  token: string | null;
  onAuthenticated: (token: string, user: UserProfile) => void;
}

export function AuthModal({ open, onClose, user, token, onAuthenticated }: AuthModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [tab, setTab] = useState<"demo" | "login" | "signup" | "profile">(user ? "profile" : "demo");

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState(user?.name || "Aarav");
  const [city, setCity] = useState(user?.city || "Bengaluru");
  const [address, setAddress] = useState(user?.address || "Indiranagar, Bengaluru");
  const [diet, setDiet] = useState<DietType>(user?.diet || "veg");
  const [allergens, setAllergens] = useState<string[]>(user?.allergens || ["peanut"]);
  const [budget, setBudget] = useState<number>(user?.budget || 500);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (user) {
      setName(user.name);
      setCity(user.city);
      setAddress(user.address);
      setDiet(user.diet);
      setAllergens(user.allergens || []);
      setBudget(user.budget);
      setTab("profile");
    }
  }, [user]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open]);

  // Safari fallback for closedby="any" light dismiss (Modern Web Guidance)
  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (tab === "demo") {
        const res = await createDemoToken({ diet, allergens, city, budget });
        onAuthenticated(res.token, res.profile);
        onClose();
      } else if (tab === "login") {
        const res = await login({ email, password });
        onAuthenticated(res.token, res.user);
        onClose();
      } else if (tab === "signup") {
        const res = await signup({ email, password, name, city, address, diet, allergens, budget });
        onAuthenticated(res.token, res.user);
        onClose();
      } else if (tab === "profile" && token) {
        const updated = await updateProfile(token, { name, city, address, diet, allergens, budget });
        onAuthenticated(token, updated);
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: "any" } as Record<string, string>)}
      aria-labelledby={titleId}
      onClose={onClose}
      className="m-auto w-full max-w-lg rounded-2xl border border-orange-200 bg-white p-0 shadow-2xl"
    >
      <div className="flex items-center justify-between border-b border-slate-100 px-6 py-4">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-5 w-5 text-orange-600" aria-hidden="true" />
          <h1 id={titleId} className="text-lg font-semibold text-slate-900">
            {user ? "Dietary Profile & Account" : "Sign In or Start Quick Profile"}
          </h1>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close modal"
          className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
        >
          <X className="h-5 w-5" aria-hidden="true" />
        </button>
      </div>

      <div className="flex gap-1 border-b border-slate-100 bg-slate-50 px-6 py-2 text-sm">
        {user && (
          <button
            type="button"
            onClick={() => setTab("profile")}
            className={`rounded-lg px-3 py-1.5 font-medium ${tab === "profile" ? "bg-white text-orange-600 shadow-xs" : "text-slate-600 hover:text-slate-900"}`}
          >
            My Profile
          </button>
        )}
        <button
          type="button"
          onClick={() => setTab("demo")}
          className={`flex items-center gap-1 rounded-lg px-3 py-1.5 font-medium ${tab === "demo" ? "bg-white text-orange-600 shadow-xs" : "text-slate-600 hover:text-slate-900"}`}
        >
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" /> Quick Profile
        </button>
        <button
          type="button"
          onClick={() => setTab("login")}
          className={`flex items-center gap-1 rounded-lg px-3 py-1.5 font-medium ${tab === "login" ? "bg-white text-orange-600 shadow-xs" : "text-slate-600 hover:text-slate-900"}`}
        >
          <LogIn className="h-3.5 w-3.5" aria-hidden="true" /> Log In
        </button>
        <button
          type="button"
          onClick={() => setTab("signup")}
          className={`flex items-center gap-1 rounded-lg px-3 py-1.5 font-medium ${tab === "signup" ? "bg-white text-orange-600 shadow-xs" : "text-slate-600 hover:text-slate-900"}`}
        >
          <UserPlus className="h-3.5 w-3.5" aria-hidden="true" /> Sign Up
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4 p-6">
        {error && (
          <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </div>
        )}

        {(tab === "login" || tab === "signup") && (
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="auth-email" className="mb-1 block text-xs font-medium text-slate-700">
                Email
              </label>
              <input
                id="auth-email"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="you@example.com"
              />
            </div>
            <div>
              <label htmlFor="auth-password" className="mb-1 block text-xs font-medium text-slate-700">
                Password
              </label>
              <input
                id="auth-password"
                type="password"
                required
                autoComplete={tab === "login" ? "current-password" : "new-password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="••••••"
              />
            </div>
          </div>
        )}

        {tab !== "login" && (
          <>
            {(tab === "signup" || tab === "profile") && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label htmlFor="prof-name" className="mb-1 block text-xs font-medium text-slate-700">
                    Name
                  </label>
                  <input
                    id="prof-name"
                    type="text"
                    autoComplete="name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="prof-addr" className="mb-1 block text-xs font-medium text-slate-700">
                    Delivery Address
                  </label>
                  <input
                    id="prof-addr"
                    type="text"
                    autoComplete="street-address"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
              </div>
            )}

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label htmlFor="prof-city" className="mb-1 block text-xs font-medium text-slate-700">
                  City
                </label>
                <select
                  id="prof-city"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="prof-diet" className="mb-1 block text-xs font-medium text-slate-700">
                  Diet (enforced)
                </label>
                <select
                  id="prof-diet"
                  value={diet}
                  onChange={(e) => setDiet(e.target.value as DietType)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                >
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain (strict)</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-Veg</option>
                </select>
              </div>

              <div>
                <label htmlFor="prof-budget" className="mb-1 block text-xs font-medium text-slate-700">
                  Budget (₹)
                </label>
                <input
                  id="prof-budget"
                  type="number"
                  min={50}
                  max={50000}
                  value={budget}
                  onChange={(e) => setBudget(Number(e.target.value) || 500)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <fieldset>
              <legend className="mb-1.5 text-xs font-medium text-slate-700">
                Restricted Allergens (blocked in backend &amp; MCP code)
              </legend>
              <div className="flex flex-wrap gap-2">
                {ALLERGENS.map((alg) => {
                  const checked = allergens.includes(alg);
                  return (
                    <label
                      key={alg}
                      className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
                        checked
                          ? "border-red-300 bg-red-50 text-red-700"
                          : "border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleAllergen(alg)}
                        className="accent-red-600"
                      />
                      {alg.replace("_", " ")}
                    </label>
                  );
                })}
              </div>
            </fieldset>
          </>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-orange-600 px-5 py-2 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-60"
          >
            {loading
              ? "Saving..."
              : tab === "demo"
              ? "Launch Instant Profile"
              : tab === "login"
              ? "Log In"
              : tab === "signup"
              ? "Create Account"
              : "Save Profile"}
          </button>
        </div>
      </form>
    </dialog>
  );
}
