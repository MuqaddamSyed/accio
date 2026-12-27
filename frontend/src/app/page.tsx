"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Send,
  Sparkles,
  User as UserIcon,
  MapPin,
  Shield,
  CloudRain,
  Sun,
  Snowflake,
  Compass,
  Server,
} from "lucide-react";
import {
  API_BASE,
  addCartItem,
  cancelOrderApi,
  clearCartApi,
  createDemoToken,
  createGroupOrderApi,
  fetchCart,
  fetchOrders,
  fetchProfile,
  placeOrderApi,
  previewOrderApi,
  streamGenieChat,
  syncGroupToCartApi,
  tickSimulator,
  updateCartItemQty,
} from "@/lib/api";
import type {
  CartState,
  ChatMessageItem,
  GroupOrderState,
  OrderPreview,
  OrderState,
  UserProfile,
} from "@/lib/types";
import { AuthModal } from "@/components/AuthModal";
import { CartPanel } from "@/components/CartPanel";
import { ExploreModal } from "@/components/ExploreModal";
import { ToolTrace } from "@/components/ToolTrace";
import { VoiceControls } from "@/components/VoiceControls";

const STORAGE_TOKEN = "twiggy_token";
const STORAGE_SESSION = "twiggy_chat_session";

function getMealContext(): { label: string; hour: number } {
  const hour = new Date().getHours();
  if (hour >= 6 && hour < 11) return { label: "Breakfast", hour };
  if (hour >= 11 && hour < 16) return { label: "Lunch", hour };
  if (hour >= 16 && hour < 19) return { label: "Evening Snacks", hour };
  if (hour >= 19 && hour < 23) return { label: "Dinner", hour };
  return { label: "Late Night", hour };
}

export default function HomePage() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [busyCart, setBusyCart] = useState(false);

  const [cart, setCart] = useState<CartState | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [activeOrder, setActiveOrder] = useState<OrderState | null>(null);
  const [groupOrder, setGroupOrder] = useState<GroupOrderState | null>(null);

  const [authOpen, setAuthOpen] = useState(false);
  const [exploreOpen, setExploreOpen] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(false);
  const [weatherHint, setWeatherHint] = useState<string>("pleasant");
  const [liveAnnouncement, setLiveAnnouncement] = useState("");

  const chatEndRef = useRef<HTMLDivElement>(null);
  const mealCtx = useMemo(() => getMealContext(), []);

  const refreshUserState = useCallback(async (tok: string) => {
    const [prof, crt, ords] = await Promise.all([
      fetchProfile(tok),
      fetchCart(tok),
      fetchOrders(tok),
    ]);
    setUser(prof);
    setCart(crt);
    if (ords.orders.length > 0) {
      setActiveOrder(ords.orders[0]);
    } else {
      setActiveOrder(null);
    }
  }, []);

  // Bootstrap saved session or instant demo profile
  useEffect(() => {
    const init = async () => {
      const savedToken = localStorage.getItem(STORAGE_TOKEN);
      const savedSess = localStorage.getItem(STORAGE_SESSION);
      if (savedSess) setSessionId(savedSess);

      if (savedToken) {
        try {
          setToken(savedToken);
          await refreshUserState(savedToken);
          return;
        } catch {
          localStorage.removeItem(STORAGE_TOKEN);
        }
      }
      const demo = await createDemoToken({
        diet: "veg",
        allergens: ["peanut"],
        city: "Bengaluru",
        budget: 500,
      });
      localStorage.setItem(STORAGE_TOKEN, demo.token);
      setToken(demo.token);
      await refreshUserState(demo.token);
    };
    init().catch(console.error);
  }, [refreshUserState]);

  // Initial welcome message
  useEffect(() => {
    if (user && messages.length === 0) {
      const fav = user.preferences?.last_restaurant_name;
      const usualNote = fav ? ` Want your usual from **${fav}**?` : "";
      setMessages([
        {
          id: "welcome",
          role: "assistant",
          content: `Namaste ${user.name}! I'm **Genie**, your Twiggy MCP assistant in **${user.city}**. Your guardrails are active (${user.diet.toUpperCase()}${
            user.allergens.length ? `, no ${user.allergens.join(", ")}` : ""
          }).${usualNote} Tell me what you're craving in English or Hinglish!`,
        },
      ]);
    }
  }, [user, messages.length]);

  // Live SSE Order Updates pushed into UI & chat (G3)
  useEffect(() => {
    if (!token) return;
    const es = new EventSource(`${API_BASE}/api/events/orders?token=${encodeURIComponent(token)}`);
    es.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.order_id && data.status) {
          setActiveOrder(data as OrderState);
          setLiveAnnouncement(`Order ${data.order_id} moved to ${data.status}`);
          setMessages((prev) => {
            const tag = `order-status-${data.order_id}-${data.status}`;
            if (prev.some((m) => m.id === tag)) return prev;
            return [
              ...prev,
              {
                id: tag,
                role: "assistant",
                content: `Live update for **${data.order_id}** (${data.restaurant_name}): status is now **${data.status.replace(
                  /_/g,
                  " "
                )}**${data.eta_minutes > 0 ? ` · ETA ${data.eta_minutes} min` : ""}.`,
              },
            ];
          });
        }
      } catch {
        // ignore keepalive parse
      }
    };
    return () => es.close();
  }, [token]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const speak = useCallback(
    (text: string) => {
      if (!ttsEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
      window.speechSynthesis.cancel();
      const clean = text.replace(/\*\*/g, "");
      const utter = new SpeechSynthesisUtterance(clean);
      utter.lang = "en-IN";
      window.speechSynthesis.speak(utter);
    },
    [ttsEnabled]
  );

  const sendMessage = async (textToSend?: string, confirmedHighValue = false) => {
    const msg = (textToSend ?? input).trim();
    if (!msg || !token || streaming) return;
    if (!textToSend) setInput("");

    const userMsg: ChatMessageItem = {
      id: `u-${Date.now()}`,
      role: "user",
      content: msg,
    };
    const assistantId = `a-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      userMsg,
      { id: assistantId, role: "assistant", content: "", tool_calls: [], streaming: true },
    ]);
    setStreaming(true);

    try {
      await streamGenieChat(
        token,
        {
          message: msg,
          session_id: sessionId,
          confirmed_high_value: confirmedHighValue,
          weather_hint: weatherHint,
          local_hour: mealCtx.hour,
        },
        {
          onSession: (sid) => {
            setSessionId(sid);
            localStorage.setItem(STORAGE_SESSION, sid);
          },
          onToolCall: (tc) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId ? { ...m, tool_calls: [...(m.tool_calls || []), tc] } : m
              )
            );
          },
          onToolResult: (toolName, result) => {
            setMessages((prev) =>
              prev.map((m) => {
                if (m.id !== assistantId) return m;
                const list = [...(m.tool_calls || [])];
                for (let i = list.length - 1; i >= 0; i--) {
                  if (list[i].tool === toolName && !list[i].result) {
                    list[i] = { ...list[i], result };
                    break;
                  }
                }
                return { ...m, tool_calls: list };
              })
            );
          },
          onToken: (chunk) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + chunk } : m))
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === assistantId
                  ? {
                      ...m,
                      content: done.reply,
                      tool_calls: done.tool_calls,
                      streaming: false,
                    }
                  : m
              )
            );
            setCart(done.cart);
            setPreview(done.pending_confirmation);
            if (done.active_order) {
              setActiveOrder(done.active_order);
              setLiveAnnouncement(`Order ${done.active_order.order_id} placed`);
            }
            speak(done.reply);
          },
        }
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                content: err instanceof Error ? err.message : "Failed to reach Genie backend.",
                streaming: false,
              }
            : m
        )
      );
    } finally {
      setStreaming(false);
    }
  };

  const quickSuggestions = useMemo(() => {
    const base = [
      "Order something spicy under ₹300 arriving in 30 mins",
      "Kuch light aur tasty dikhao 250 ke andar",
      "Make it two",
      "Swap for something less spicy",
    ];
    if (weatherHint === "rainy") {
      base[1] = "Baarish ho rahi hai, kuch garma-garam spicy suggest karo";
    } else if (weatherHint === "hot") {
      base[1] = "It's super hot today — light meal or cold dessert under ₹200";
    }
    if (user?.preferences?.last_restaurant_name) {
      base.unshift(`Order my usual from ${user.preferences.last_restaurant_name}`);
    }
    return base.slice(0, 4);
  }, [weatherHint, user]);

  const handleAuthenticated = async (newToken: string, newUser: UserProfile) => {
    localStorage.setItem(STORAGE_TOKEN, newToken);
    localStorage.removeItem(STORAGE_SESSION);
    setToken(newToken);
    setUser(newUser);
    setSessionId(null);
    setPreview(null);
    setMessages([]);
    await refreshUserState(newToken);
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    if (!token) return;
    setBusyCart(true);
    try {
      const updated = await updateCartItemQty(token, dishId, qty);
      setCart(updated);
      setPreview(null);
    } finally {
      setBusyCart(false);
    }
  };

  const handleClearCart = async () => {
    if (!token) return;
    setBusyCart(true);
    try {
      setCart(await clearCartApi(token));
      setPreview(null);
    } finally {
      setBusyCart(false);
    }
  };

  const handlePreviewOrder = async () => {
    if (!token) return;
    setBusyCart(true);
    try {
      const p = await previewOrderApi(token);
      setPreview(p);
    } finally {
      setBusyCart(false);
    }
  };

  const handleConfirmOrder = async (confId: string, highValueAck: boolean) => {
    if (!token) return;
    setBusyCart(true);
    try {
      const ord = await placeOrderApi(token, confId, highValueAck);
      setActiveOrder(ord);
      setPreview(null);
      setCart(await fetchCart(token));
      setMessages((prev) => [
        ...prev,
        {
          id: `placed-${ord.order_id}`,
          role: "assistant",
          content: `Order **${ord.order_id}** placed at **${ord.restaurant_name}** for ₹${ord.total_amount}. Live tracking is active!`,
        },
      ]);
    } finally {
      setBusyCart(false);
    }
  };

  const handleCreateGroup = async () => {
    if (!token) return;
    setBusyCart(true);
    try {
      const g = await createGroupOrderApi(token, cart?.restaurant?.id);
      setGroupOrder(g);
    } finally {
      setBusyCart(false);
    }
  };

  const handleSyncGroup = async (code: string) => {
    if (!token) return;
    setBusyCart(true);
    try {
      const res = await syncGroupToCartApi(token, code);
      setCart(res.cart);
      setPreview(null);
      if (res.skipped.length > 0) {
        setMessages((prev) => [
          ...prev,
          {
            id: `grp-skip-${Date.now()}`,
            role: "assistant",
            content: `Synced group cart! Note: skipped ${res.skipped
              .map((s) => `${s.dish} (${s.reason})`)
              .join("; ")}.`,
          },
        ]);
      }
    } finally {
      setBusyCart(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col">
      <div aria-live="polite" className="sr-only">
        {liveAnnouncement}
      </div>

      <header className="sticky top-0 z-20 border-b border-orange-100 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-orange-600 text-white shadow-xs">
              <Sparkles className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-base font-bold tracking-tight text-slate-900">Twiggy Genie</h1>
              <p className="text-xs text-slate-500">
                MCP Food Agent · {mealCtx.label} in {user?.city || "Bengaluru"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Weather / Context Switcher (Bonus) */}
            <div
              role="group"
              aria-label="Weather context"
              className="hidden items-center gap-1 rounded-xl border border-slate-200 bg-slate-50 p-1 sm:flex"
            >
              {[
                { id: "pleasant", label: "Auto", Icon: Sun },
                { id: "rainy", label: "Rainy", Icon: CloudRain },
                { id: "hot", label: "Hot", Icon: Snowflake },
              ].map(({ id, label, Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setWeatherHint(id)}
                  className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium transition ${
                    weatherHint === id
                      ? "bg-white text-orange-600 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" aria-hidden="true" /> {label}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={() => setExploreOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Compass className="h-4 w-4 text-orange-600" aria-hidden="true" /> Browse Menus
            </button>

            <a
              href={`${API_BASE}/docs`}
              target="_blank"
              rel="noreferrer"
              className="hidden items-center gap-1 rounded-xl border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:text-slate-900 md:inline-flex"
            >
              <Server className="h-3.5 w-3.5 text-emerald-600" aria-hidden="true" /> /mcp &amp; API
            </a>

            {user && (
              <button
                type="button"
                onClick={() => setAuthOpen(true)}
                className="inline-flex items-center gap-2 rounded-xl border border-orange-200 bg-orange-50 px-3 py-1.5 text-xs font-semibold text-orange-900 hover:bg-orange-100"
              >
                <UserIcon className="h-3.5 w-3.5 text-orange-600" aria-hidden="true" />
                <span>{user.name}</span>
                <span className="rounded bg-white px-1.5 py-0.5 text-[10px] uppercase text-emerald-700">
                  {user.diet}
                </span>
                {user.allergens.length > 0 && (
                  <span className="hidden items-center gap-0.5 rounded bg-red-100 px-1.5 py-0.5 text-[10px] text-red-700 sm:inline-flex">
                    <Shield className="h-2.5 w-2.5" aria-hidden="true" /> No {user.allergens.join(", ")}
                  </span>
                )}
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-7xl flex-1 gap-5 px-4 py-5 lg:grid-cols-12">
        {/* Streaming Genie Chat Column */}
        <section
          aria-label="Genie Conversational Ordering"
          className="flex h-[calc(100vh-110px)] flex-col overflow-hidden rounded-2xl border border-orange-100 bg-white shadow-xs lg:col-span-8"
        >
          {user && (
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 bg-orange-50/40 px-4 py-2 text-xs text-slate-600">
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3.5 w-3.5 text-orange-600" aria-hidden="true" />
                Delivering to <strong className="text-slate-900">{user.address}</strong>
              </span>
              <span>Default budget: ₹{user.budget}</span>
            </div>
          )}

          <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-5">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                    m.role === "user"
                      ? "bg-orange-600 text-white"
                      : "border border-slate-200 bg-slate-50/70 text-slate-900"
                  }`}
                >
                  <div className="whitespace-pre-wrap">{m.content || (m.streaming ? "Thinking..." : "")}</div>
                  {m.role === "assistant" && m.tool_calls && m.tool_calls.length > 0 && (
                    <ToolTrace traces={m.tool_calls} />
                  )}
                </div>
              </div>
            ))}
            <div ref={chatEndRef} />
          </div>

          {/* Quick Prompt Chips */}
          <div className="flex flex-wrap gap-1.5 border-t border-slate-100 bg-slate-50/60 px-4 py-2">
            {quickSuggestions.map((s) => (
              <button
                key={s}
                type="button"
                disabled={streaming}
                onClick={() => sendMessage(s)}
                className="rounded-full border border-orange-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-orange-400 hover:text-orange-700 disabled:opacity-50"
              >
                {s}
              </button>
            ))}
          </div>

          {/* Input Bar + Voice Controls */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage();
            }}
            className="flex items-center gap-2 border-t border-slate-200 bg-white p-3"
          >
            <VoiceControls
              onTranscript={(spoken) => sendMessage(spoken)}
              ttsEnabled={ttsEnabled}
              onToggleTts={() => setTtsEnabled((v) => !v)}
            />
            <label htmlFor="genie-chat-input" className="sr-only">
              Ask Genie to order food
            </label>
            <input
              id="genie-chat-input"
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask in English or Hinglish... e.g. 'spicy veg under 300 in 30 min'"
              disabled={streaming}
              className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              aria-label="Send message"
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-orange-700 disabled:opacity-50"
            >
              <Send className="h-4 w-4" aria-hidden="true" />
              <span className="hidden sm:inline">{streaming ? "Working..." : "Send"}</span>
            </button>
          </form>
        </section>

        {/* Live Cart, Group Order & Order Tracker Column */}
        <div className="lg:col-span-4">
          <CartPanel
            cart={cart}
            preview={preview}
            activeOrder={activeOrder}
            groupOrder={groupOrder}
            busy={busyCart}
            onUpdateQty={handleUpdateQty}
            onClearCart={handleClearCart}
            onPreviewOrder={handlePreviewOrder}
            onConfirmOrder={handleConfirmOrder}
            onCancelOrder={async (oid) => {
              if (!token) return;
              setActiveOrder(await cancelOrderApi(token, oid));
            }}
            onTickSimulator={async () => {
              if (!token) return;
              await tickSimulator(token);
              const ords = await fetchOrders(token);
              if (ords.orders[0]) setActiveOrder(ords.orders[0]);
            }}
            onCreateGroupOrder={handleCreateGroup}
            onSyncGroupOrder={handleSyncGroup}
          />
        </div>
      </main>

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        user={user}
        token={token}
        onAuthenticated={handleAuthenticated}
      />

      <ExploreModal
        open={exploreOpen}
        onClose={() => setExploreOpen(false)}
        token={token}
        city={user?.city || "Bengaluru"}
        onAddDish={async (dishId) => {
          if (!token) return;
          setCart(await addCartItem(token, dishId, 1, false));
          setPreview(null);
        }}
      />
    </div>
  );
}
