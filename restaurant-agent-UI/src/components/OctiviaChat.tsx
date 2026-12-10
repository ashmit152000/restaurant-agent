"use client";

import { useEffect, useRef, useState } from "react";
import type { Octivia } from "@/hooks/useOctivia";
import { orderDish, selectDish } from "@/lib/api";
import { rupees, STEPS, type Stage } from "@/lib/status";
import { ChatMenuCards, QuantityPicker } from "./ChatMenu";
import { MiniCup } from "./CoffeeCup";
import { IconChat, IconCloche, IconLedger, IconPan, Star } from "./Icons";

const THINKING = ["Reading your order…", "Checking the pantry…", "Consulting the chef…", "Warming the plates…"];

const STARTERS = [
  { label: "Show me the menu", message: "Show me the menu" },
  { label: "Do you have pizzas?", message: "Do you have pizzas?" },
  { label: "2 chicken biryani", message: "2 chicken biryani" },
];

const STEP_ICONS = [IconChat, IconLedger, IconPan, IconCloche];

type Props = {
  chat: Octivia;
  onClose: () => void;
  onNewOrder: () => void;
  onRedirectHome: () => void;
};

export function OctiviaChat({ chat, onClose, onNewOrder, onRedirectHome }: Props) {
  const [draft, setDraft] = useState("");
  const [tick, setTick] = useState(0);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const { messages, options, busy, typing, ending, awaiting, order, stage, menuCards, quantityPrompt, status } = chat;
  const idle = !busy && !typing && !ending;
  const canType = idle && awaiting !== null;

  useEffect(() => {
    const t = setInterval(() => setTick((n) => n + 1), 1400);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden"; // full-screen chat: keep the page behind from scrolling
    return () => {
      clearInterval(t);
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prevOverflow;
    };
  }, [onClose]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, busy, typing, options.length, ending, menuCards.length, quantityPrompt]);

  useEffect(() => {
    if (canType) inputRef.current?.focus();
  }, [canType]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canType || !draft.trim()) return;
    chat.send(draft);
    setDraft("");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center sm:p-6">
      <div className="fade-in absolute inset-0 bg-night/55 backdrop-blur-[4px]" onClick={onClose} />

      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Chat with OCTIVIA"
        className="pop-in relative flex h-dvh w-full flex-col overflow-hidden bg-canvas shadow-[0_40px_90px_-25px_rgba(21,17,14,0.7)] sm:h-[min(860px,90dvh)] sm:max-w-3xl sm:rounded-lg sm:border sm:border-gold/30"
      >
        {/* header */}
        <div className="relative bg-night px-6 pb-5 pt-6 text-paper">
          <div className="mx-auto w-full max-w-3xl">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3.5">
              <div className="relative grid h-12 w-12 place-items-center rounded-full border border-gold/60 bg-night">
                <MiniCup size={30} />
                <span className="absolute bottom-0 right-0 h-3 w-3 rounded-full border-2 border-night bg-sage" />
              </div>
              <div>
                <p className="font-display text-2xl leading-none font-semibold tracking-wide">OCTIVIA</p>
                <p className="mt-1.5 text-[11px] tracking-[0.2em] text-gold-light/80 uppercase">
                  {busy ? THINKING[tick % THINKING.length] : "Your maître d' · RAAYS FOOD INC."}
                </p>
              </div>
            </div>
            <button
              onClick={onClose}
              aria-label="Close chat"
              className="grid h-10 w-10 place-items-center rounded-full text-2xl font-light text-paper/60 transition hover:rotate-90 hover:text-paper"
            >
              ×
            </button>
          </div>
          <OrderTracker stage={stage} />
          {order?.dish_name && (
            <div
              key={`${order.dish_name}-${order.required_qty}`}
              className="pop-in mt-4 flex items-center justify-between border-t border-gold/25 pt-3 text-sm"
            >
              <span className="truncate">
                <span className="text-[10px] tracking-[0.25em] text-gold-light/70 uppercase">Your order · </span>
                <span className="font-display text-lg italic">
                  {order.required_qty ? `${order.required_qty} × ` : ""}
                  {order.dish_name}
                </span>
              </span>
              {order.total_price ? <span className="font-display text-lg text-gold-light">{rupees(order.total_price)}</span> : null}
            </div>
          )}
          </div>
        </div>
        <div className="h-[3px] bg-gradient-to-r from-gold/0 via-gold to-gold/0" />

        {/* messages */}
        <div ref={scrollRef} className="paper relative flex-1 overflow-y-auto px-5 py-6 sm:py-8">
          <div className="mx-auto w-full max-w-3xl space-y-4">
          {messages.map((m) => (
            <Bubble key={m.id} role={m.role} text={m.text} />
          ))}

          {(busy || typing) && (
            <div className="pop-in flex items-end gap-2.5">
              <Avatar />
              <div className="typing flex gap-1.5 rounded-2xl rounded-bl-sm border border-line bg-paper px-4 py-3.5">
                <span className="h-1.5 w-1.5 rounded-full bg-wine" />
                <span className="h-1.5 w-1.5 rounded-full bg-wine" />
                <span className="h-1.5 w-1.5 rounded-full bg-wine" />
              </div>
            </div>
          )}

          {idle && menuCards.length > 0 && (
            <ChatMenuCards items={menuCards} onPick={(item) => chat.send(selectDish(item.id), item.name)} />
          )}

          {idle && quantityPrompt && (
            <QuantityPicker
              key={quantityPrompt.menu_item_id}
              prompt={quantityPrompt}
              onConfirm={(qty) =>
                chat.send(orderDish(quantityPrompt.menu_item_id, qty), `${qty} × ${quantityPrompt.dish_name}`)
              }
              onDecline={status === "MENU_INQUIRY" && options.length === 0 ? () => chat.send("no thanks") : undefined}
            />
          )}

          {options.length > 0 && idle && (
            <div className="flex flex-col gap-2 pl-11 pt-1">
              {options.map((o, i) => (
                <button
                  key={o.id}
                  onClick={() => chat.send(o.id, o.label)}
                  className="pop-in group flex items-center gap-3 rounded-sm border border-line bg-paper px-4 py-3 text-left text-sm transition hover:border-wine hover:shadow-[0_10px_25px_-15px_rgba(122,31,48,0.6)]"
                  style={{ animationDelay: `${i * 90}ms` }}
                >
                  <span className="font-display text-xl text-gold italic">{["i", "ii", "iii", "iv"][i] ?? i + 1}</span>
                  {o.label}
                  <span className="ml-auto text-wine opacity-0 transition group-hover:translate-x-1 group-hover:opacity-100">→</span>
                </button>
              ))}
            </div>
          )}

          {ending === "served" && <ServedCard onNewOrder={onNewOrder} />}
          {ending === "user" && <EndCard onNewOrder={onNewOrder} />}
          </div>
        </div>

        {/* composer */}
        <form onSubmit={submit} className="border-t border-line bg-paper px-4 pb-4 pt-3">
          <div className="mx-auto w-full max-w-3xl">
          {idle && awaiting === "order" && messages.length <= 2 && menuCards.length === 0 && (
            <div className="mb-3 flex gap-2 overflow-x-auto pb-1">
              {STARTERS.map((s) => (
                <button
                  type="button"
                  key={s.message}
                  onClick={() => chat.send(s.message)}
                  className="shrink-0 rounded-full border border-line px-3.5 py-1.5 text-xs text-muted transition hover:border-wine hover:text-wine"
                >
                  {s.label}
                </button>
              ))}
            </div>
          )}
          <div className="flex items-center gap-2 rounded-full border border-line bg-canvas p-1.5 pl-5 transition focus-within:border-wine">
            <input
              ref={inputRef}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              disabled={!canType}
              maxLength={1000}
              placeholder={
                ending
                  ? "Session ended"
                  : awaiting === "decision"
                    ? "Choose an option or type your reply…"
                    : "Ask about a dish, or order: “2 masala dosa”"
              }
              className="flex-1 bg-transparent text-sm outline-none placeholder:text-muted/60 disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={!canType || !draft.trim()}
              aria-label="Send"
              className="grid h-10 w-10 place-items-center rounded-full bg-wine text-paper transition hover:bg-wine-dark disabled:opacity-30"
            >
              ↑
            </button>
          </div>
          </div>
        </form>

        {ending === "redirect" && <RedirectOverlay onDone={onRedirectHome} />}
      </aside>
    </div>
  );
}

function Avatar({ error = false }: { error?: boolean }) {
  return (
    <div
      className={`grid h-8 w-8 shrink-0 place-items-center rounded-full border ${error ? "border-danger/50 bg-paper text-danger" : "border-gold/60 bg-night"}`}
    >
      {error ? "!" : <MiniCup size={20} />}
    </div>
  );
}

function Bubble({ role, text }: { role: "agent" | "user" | "error"; text: string }) {
  if (role === "user") {
    return (
      <div className="pop-in flex justify-end">
        <p className="max-w-[80%] whitespace-pre-line rounded-2xl rounded-br-sm bg-wine px-4 py-2.5 text-sm text-paper shadow-[0_10px_20px_-12px_rgba(122,31,48,0.7)]">
          {text}
        </p>
      </div>
    );
  }
  const isError = role === "error";
  // Options are rendered as buttons, so drop the numbered list from the agent text.
  const clean = isError ? text : text.replace(/\n\s+\d\.\s.*$/gm, "").replace(/\n+Or choose:\s*$/, "").trim();
  return (
    <div className="pop-in flex items-end gap-2.5">
      <Avatar error={isError} />
      <p
        className={`max-w-[82%] whitespace-pre-line rounded-2xl rounded-bl-sm border px-4 py-2.5 text-sm leading-relaxed ${
          isError ? "border-danger/30 bg-danger/5 text-ink" : "border-line bg-paper text-ink"
        }`}
      >
        {clean}
      </p>
    </div>
  );
}

function OrderTracker({ stage }: { stage: Stage }) {
  return (
    <div className="mt-6 flex items-center">
      {STEPS.map((s, i) => {
        const done = i < stage.index || stage.tone === "done";
        const current = i === stage.index && stage.tone !== "done";
        const tone = current ? stage.tone : done ? "done" : "idle";
        const Icon = STEP_ICONS[i];
        const ring = {
          done: "border-gold bg-gold text-night",
          active: "step-active border-gold-light bg-wine text-paper",
          warn: "step-active border-gold bg-gold/20 text-gold-light",
          fail: "shake border-danger bg-danger text-paper",
          idle: "border-paper/15 text-paper/35",
        }[tone];
        return (
          <div key={s.key} className="flex flex-1 items-center last:flex-none">
            <div className="flex flex-col items-center gap-1.5">
              <div
                key={`${tone}-${i}`}
                className={`grid h-9 w-9 place-items-center rounded-full border transition-all duration-500 ${ring}`}
              >
                {tone === "done" ? (
                  <span className="text-sm">✓</span>
                ) : tone === "fail" ? (
                  <span className="text-sm">✕</span>
                ) : (
                  <Icon className="h-5 w-5" />
                )}
              </div>
              <span className={`text-[9px] tracking-[0.2em] uppercase ${tone === "idle" ? "text-paper/35" : "text-paper/85"}`}>
                {s.label}
              </span>
            </div>
            {i < STEPS.length - 1 && (
              <div className="relative mx-1.5 mb-5 h-px flex-1 bg-paper/15">
                <div
                  className="absolute inset-y-0 left-0 bg-gold transition-all duration-500"
                  style={{ width: i < stage.index || stage.tone === "done" ? "100%" : "0%" }}
                />
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

// Deterministic confetti (no Math.random during render).
const CONFETTI = (() => {
  let seed = 7;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
  const colors = ["#7a1f30", "#b08d57", "#d9bf8c", "#4e6e4f", "#f1eadc"];
  return Array.from({ length: 46 }, (_, i) => ({
    left: `${45 + rnd() * 10}%`,
    dx: `${(rnd() - 0.5) * 420}px`,
    dy: `${-120 - rnd() * 260}px`,
    rot: `${rnd() * 720 - 360}deg`,
    color: colors[i % colors.length],
    w: 5 + rnd() * 5,
    h: 8 + rnd() * 8,
    delay: `${rnd() * 0.25}s`,
    round: i % 3 === 0,
  }));
})();

function ServedCard({ onNewOrder }: { onNewOrder: () => void }) {
  return (
    <div className="pop-in relative mt-4 rounded-sm border border-gold/50 bg-paper p-7 text-center">
      <div aria-hidden className="pointer-events-none absolute inset-2 rounded-sm border border-gold/25" />
      <div aria-hidden className="pointer-events-none absolute inset-x-0 bottom-1/2">
        {CONFETTI.map((c, i) => (
          <span
            key={i}
            className="confetti-piece absolute"
            style={
              {
                left: c.left,
                width: c.w,
                height: c.h,
                background: c.color,
                borderRadius: c.round ? "9999px" : "1px",
                animationDelay: c.delay,
                "--dx": c.dx,
                "--dy": c.dy,
                "--rot": c.rot,
              } as React.CSSProperties
            }
          />
        ))}
      </div>
      <IconCloche className="mx-auto h-12 w-12 text-wine" lidClass="lift" />
      <p className="mt-3 font-display text-4xl font-medium italic">Bon appétit</p>
      <p className="mt-2 text-sm text-muted">Your order has been served. Thank you for dining with RAAYS FOOD INC.</p>
      <button
        onClick={onNewOrder}
        className="mt-6 rounded-full bg-wine px-6 py-2.5 text-xs font-medium tracking-[0.2em] text-paper uppercase transition hover:bg-wine-dark"
      >
        Order something else
      </button>
    </div>
  );
}

function EndCard({ onNewOrder }: { onNewOrder: () => void }) {
  return (
    <div className="pop-in mt-4 rounded-sm border border-line bg-paper p-7 text-center">
      <div className="ornament mx-auto max-w-[10rem]">
        <Star className="h-2.5 w-2.5" />
      </div>
      <p className="mt-3 font-display text-3xl italic">Until next time</p>
      <p className="mt-1 text-sm text-muted">Your session has ended. We hope to see you again soon.</p>
      <button
        onClick={onNewOrder}
        className="mt-5 rounded-full border border-wine px-5 py-2 text-xs font-medium tracking-[0.2em] text-wine uppercase transition hover:bg-wine hover:text-paper"
      >
        Start a new order
      </button>
    </div>
  );
}

function RedirectOverlay({ onDone }: { onDone: () => void }) {
  useEffect(() => {
    const t = setTimeout(onDone, 4500);
    return () => clearTimeout(t);
  }, [onDone]);

  return (
    <div className="fade-in absolute inset-0 z-10 grid place-items-center bg-night/95 p-8 text-center text-paper backdrop-blur">
      <div>
        <div className="ornament mx-auto max-w-[12rem]">
          <Star className="h-3 w-3" />
        </div>
        <p className="mt-5 font-display text-4xl italic">Our sincere apologies</p>
        <p className="mt-3 text-sm text-paper/65">
          We&apos;ve reached the maximum number of retries for this order. Taking you back to the home page…
        </p>
        <div className="mx-auto mt-7 h-px w-56 overflow-hidden bg-paper/15">
          <div className="countdown-bar h-full bg-gold" />
        </div>
        <button onClick={onDone} className="mt-5 text-xs tracking-[0.2em] text-gold-light uppercase hover:underline">
          Go now
        </button>
      </div>
    </div>
  );
}
