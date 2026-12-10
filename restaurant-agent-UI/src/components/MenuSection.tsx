"use client";

import { useEffect, useMemo, useState } from "react";
import { api, API_URL, type Menu, type MenuItem } from "@/lib/api";
import { rupees } from "@/lib/status";
import { Star } from "./Icons";

type Props = { version: number; onOrder: (text: string) => void };

export function MenuSection({ version, onOrder }: Props) {
  const [menu, setMenu] = useState<Menu | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState("All");

  useEffect(() => {
    let alive = true;
    api
      .menu()
      .then((m) => {
        if (!alive) return;
        setMenu(m);
        setError(null);
      })
      .catch((e: Error) => alive && setError(e.message));
    return () => {
      alive = false;
    };
  }, [version]);

  const categories = useMemo(
    () => ["All", ...Array.from(new Set(menu?.items.map((i) => i.category) ?? []))],
    [menu],
  );

  const grouped = useMemo(() => {
    const groups = new Map<string, MenuItem[]>();
    for (const item of menu?.items ?? []) {
      if (category !== "All" && item.category !== category) continue;
      groups.set(item.category, [...(groups.get(item.category) ?? []), item]);
    }
    return [...groups.entries()];
  }, [menu, category]);

  return (
    <section id="menu" className="paper relative py-28">
      <div className="mx-auto max-w-6xl px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="text-xs tracking-[0.35em] text-wine uppercase">À la carte</p>
          <h2 className="mt-5 font-display text-5xl font-medium sm:text-6xl">
            Today&apos;s <span className="text-wine italic">menu</span>
          </h2>
          <p className="mt-4 text-muted">Stock is live: when a plate leaves the kitchen, the count goes down.</p>
          <div className="ornament mx-auto mt-8 max-w-xs">
            <Star className="h-3 w-3" />
          </div>
        </div>

        <div className="mt-10 flex flex-wrap justify-center gap-x-7 gap-y-3">
          {categories.map((c) => (
            <button
              key={c}
              onClick={() => setCategory(c)}
              className={`border-b pb-1 text-xs tracking-[0.25em] uppercase transition ${
                c === category ? "border-wine text-wine" : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {c}
            </button>
          ))}
        </div>

        {error && (
          <div className="mx-auto mt-14 max-w-xl rounded-sm border border-danger/30 bg-paper p-10 text-center">
            <p className="font-display text-3xl">The kitchen is closed for now</p>
            <p className="mt-3 text-sm text-muted">{error}</p>
            <p className="mt-5 font-mono text-xs text-muted">
              Start the backend: <span className="text-wine">uv run fastapi dev api/api.py</span> ({API_URL})
            </p>
          </div>
        )}

        {!menu && !error && (
          <div className="mt-14 grid gap-x-16 gap-y-8 md:grid-cols-2">
            {Array.from({ length: 8 }, (_, i) => (
              <div key={i} className="h-16 animate-pulse rounded-sm bg-card" />
            ))}
          </div>
        )}

        {menu && (
          <div className="relative mt-14 rounded-sm border border-line bg-paper px-6 py-12 shadow-[0_30px_60px_-40px_rgba(31,26,22,0.4)] sm:px-12">
            {/* inner frame */}
            <div aria-hidden className="pointer-events-none absolute inset-3 rounded-sm border border-gold/30" />
            <div className="relative columns-1 gap-16 md:columns-2">
              {grouped.map(([cat, items], gi) => (
                <div key={cat} className="pop-in mb-12 break-inside-avoid" style={{ animationDelay: `${gi * 70}ms` }}>
                  <h3 className="flex items-center gap-3 font-display text-2xl tracking-[0.15em] text-wine uppercase">
                    {cat}
                    <span className="h-px flex-1 bg-gold/40" />
                  </h3>
                  <ul className="mt-5 space-y-6">
                    {items.map((item) => (
                      <MenuRow key={item.id} item={item} onOrder={onOrder} />
                    ))}
                  </ul>
                </div>
              ))}
            </div>
            <p className="relative mt-2 flex items-center justify-center gap-6 text-xs text-muted">
              <span className="flex items-center gap-2">
                <VegMark veg /> Vegetarian
              </span>
              <span className="flex items-center gap-2">
                <VegMark veg={false} /> Non-vegetarian
              </span>
            </p>
          </div>
        )}
      </div>
    </section>
  );
}

function VegMark({ veg }: { veg: boolean }) {
  return (
    <span
      title={veg ? "Vegetarian" : "Non-vegetarian"}
      className={`inline-grid h-3.5 w-3.5 shrink-0 place-items-center rounded-[2px] border ${veg ? "border-sage" : "border-danger"}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${veg ? "bg-sage" : "bg-danger"}`} />
    </span>
  );
}

function MenuRow({ item, onOrder }: { item: MenuItem; onOrder: (t: string) => void }) {
  const [qty, setQty] = useState(1);
  const soldOut = item.available_qty === 0;
  const low = !soldOut && item.available_qty <= 3;
  const max = Math.max(1, item.available_qty);

  return (
    <li className="group">
      <div className="flex items-baseline">
        <span className="flex items-center gap-2">
          <VegMark veg={item.veg} />
          <span className={`font-display text-[1.45rem] font-semibold ${soldOut ? "text-muted line-through decoration-1" : ""}`}>
            {item.name}
          </span>
        </span>
        <span className="leader" />
        <span className="font-display text-xl font-semibold text-wine">{rupees(item.price)}</span>
      </div>
      <p className="mt-1 pl-[22px] font-display text-[1.05rem] text-muted italic">{item.description}</p>

      <div className="mt-2.5 flex flex-wrap items-center gap-3 pl-[22px]">
        <span
          className={`text-[10px] tracking-[0.2em] uppercase ${soldOut ? "text-danger" : low ? "text-gold" : "text-sage"}`}
        >
          {soldOut ? "Sold out today" : low ? `Only ${item.available_qty} left` : `${item.available_qty} available`}
        </span>
        {!soldOut && (
          <span className="flex items-center gap-2 opacity-100 transition sm:opacity-0 sm:group-hover:opacity-100 sm:focus-within:opacity-100">
            <span className="flex items-center rounded-full border border-line">
              <button
                aria-label={`Fewer ${item.name}`}
                onClick={() => setQty((q) => Math.max(1, q - 1))}
                className="h-7 w-7 rounded-full text-sm transition hover:bg-card"
              >
                −
              </button>
              <span className="w-5 text-center font-mono text-xs">{qty}</span>
              <button
                aria-label={`More ${item.name}`}
                onClick={() => setQty((q) => Math.min(max, q + 1))}
                className="h-7 w-7 rounded-full text-sm transition hover:bg-card"
              >
                +
              </button>
            </span>
            <button
              onClick={() => onOrder(`${qty} ${item.name}`)}
              className="rounded-full bg-wine px-3.5 py-1.5 text-[10px] font-medium tracking-[0.2em] text-paper uppercase transition hover:bg-wine-dark"
            >
              Order
            </button>
          </span>
        )}
      </div>
    </li>
  );
}
