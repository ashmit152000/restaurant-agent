"use client";

import { useState } from "react";
import type { MenuCard, QuantityPrompt } from "@/lib/api";
import { rupees } from "@/lib/status";

/** Dishes shown inside the chat. Tapping one asks OCTIVIA for that dish. */
export function ChatMenuCards({ items, onPick }: { items: MenuCard[]; onPick: (item: MenuCard) => void }) {
  return (
    <div className="ml-11 overflow-hidden rounded-sm border border-line bg-paper">
      <p className="border-b border-line px-4 py-2 text-[10px] tracking-[0.3em] text-gold uppercase">
        Tap a dish to order
      </p>
      <ul className="divide-y divide-line">
        {items.map((item, i) => {
          const soldOut = item.available_qty === 0;
          const low = !soldOut && item.available_qty <= 3;
          return (
            <li key={item.id} className="pop-in" style={{ animationDelay: `${i * 40}ms` }}>
              <button
                disabled={soldOut}
                onClick={() => onPick(item)}
                className="group flex w-full items-center gap-3 px-4 py-3 text-left transition enabled:hover:bg-canvas disabled:cursor-not-allowed"
              >
                <span
                  className={`grid h-3.5 w-3.5 shrink-0 place-items-center rounded-[2px] border ${item.veg ? "border-sage" : "border-danger"}`}
                >
                  <span className={`h-1.5 w-1.5 rounded-full ${item.veg ? "bg-sage" : "bg-danger"}`} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className={`block truncate font-display text-lg leading-tight font-semibold ${soldOut ? "text-muted line-through" : ""}`}>
                    {item.name}
                  </span>
                  <span
                    className={`text-[10px] tracking-[0.15em] uppercase ${soldOut ? "text-danger" : low ? "text-gold" : "text-sage"}`}
                  >
                    {item.category} · {soldOut ? "Sold out" : low ? `Only ${item.available_qty} left` : `${item.available_qty} available`}
                  </span>
                </span>
                <span className="font-display text-lg text-wine">{rupees(item.price)}</span>
                {!soldOut && (
                  <span className="text-wine opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100">→</span>
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/** Quantity picker capped at the stock the backend reported. */
export function QuantityPicker({
  prompt,
  onConfirm,
  onDecline,
}: {
  prompt: QuantityPrompt;
  onConfirm: (qty: number) => void;
  onDecline?: () => void;
}) {
  const max = Math.max(1, prompt.max_qty);
  const [qty, setQty] = useState(1);
  const quick = [1, 2, 3, 5].filter((n) => n < max);

  return (
    <div className="pop-in relative ml-11 rounded-sm border border-gold/50 bg-paper p-5">
      <div aria-hidden className="pointer-events-none absolute inset-1.5 rounded-sm border border-gold/20" />
      <div className="relative flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[10px] tracking-[0.3em] text-gold uppercase">How many?</p>
          <p className="mt-1 truncate font-display text-2xl font-semibold">{prompt.dish_name}</p>
          <p className="font-display text-base text-muted italic">{rupees(prompt.unit_price)} each</p>
        </div>
        <span className="shrink-0 rounded-full border border-sage/40 px-2.5 py-1 text-[10px] tracking-[0.15em] text-sage uppercase">
          {prompt.max_qty} available
        </span>
      </div>

      <div className="relative mt-4 flex items-center justify-center gap-5">
        <button
          aria-label="Decrease quantity"
          onClick={() => setQty((q) => Math.max(1, q - 1))}
          disabled={qty <= 1}
          className="grid h-10 w-10 place-items-center rounded-full border border-line text-lg transition hover:border-wine hover:text-wine disabled:opacity-30"
        >
          −
        </button>
        <span key={qty} className="pop-in w-16 text-center font-sans text-5xl font-extralight tabular-nums">
          {qty}
        </span>
        <button
          aria-label="Increase quantity"
          onClick={() => setQty((q) => Math.min(max, q + 1))}
          disabled={qty >= max}
          className="grid h-10 w-10 place-items-center rounded-full border border-line text-lg transition hover:border-wine hover:text-wine disabled:opacity-30"
        >
          +
        </button>
      </div>

      <input
        type="range"
        min={1}
        max={max}
        value={qty}
        onChange={(e) => setQty(Number(e.target.value))}
        aria-label="Quantity"
        className="relative mt-3 w-full"
      />
      <div className="relative flex justify-between text-[10px] tracking-wider text-muted uppercase">
        <span>1</span>
        <span>max {max}</span>
      </div>

      <div className="relative mt-3 flex flex-wrap gap-1.5">
        {[...quick, max].map((n) => (
          <button
            key={n}
            onClick={() => setQty(n)}
            className={`rounded-full px-3 py-1 text-xs transition ${
              n === qty ? "bg-ink text-paper" : "border border-line text-muted hover:border-wine hover:text-wine"
            }`}
          >
            {n === max ? `All ${n}` : n}
          </button>
        ))}
      </div>

      <button
        onClick={() => onConfirm(qty)}
        className="relative mt-5 flex w-full items-center justify-between rounded-full bg-wine px-5 py-3 text-sm text-paper transition hover:bg-wine-dark"
      >
        <span className="text-xs font-medium tracking-[0.15em] uppercase">
          Order {qty} × {prompt.dish_name}
        </span>
        <span className="font-display text-lg">{rupees(qty * prompt.unit_price)}</span>
      </button>
      {onDecline && (
        <button
          onClick={onDecline}
          className="relative mt-2 w-full text-center text-xs tracking-wider text-muted transition hover:text-wine"
        >
          No, thank you
        </button>
      )}
    </div>
  );
}
