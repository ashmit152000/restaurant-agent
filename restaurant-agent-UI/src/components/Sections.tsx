"use client";

import { useEffect, useState } from "react";
import { MiniCup } from "./CoffeeCup";
import { IconChat, IconCloche, IconLedger, IconPan, Star } from "./Icons";

export function Navbar({ onStart }: { onStart: () => void }) {
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header
      className={`fixed inset-x-0 top-0 z-40 transition-all duration-500 ${
        scrolled ? "border-b border-line bg-canvas/85 py-3 backdrop-blur-xl" : "py-6"
      }`}
    >
      <nav className="mx-auto flex max-w-7xl items-center justify-between px-6">
        <a href="#top" className="flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-full border border-gold/60 bg-paper">
            <MiniCup size={26} light />
          </span>
          <span className="leading-none">
            <span className="block font-display text-2xl font-semibold tracking-wide">RAAYS FOOD INC.</span>
            <span className="mt-1 block text-[10px] tracking-[0.35em] text-gold uppercase">Dining with OCTIVIA</span>
          </span>
        </a>
        <div className="hidden items-center gap-10 text-xs tracking-[0.25em] text-muted uppercase md:flex">
          <a href="#how" className="underline-grow pb-1 transition hover:text-wine">The experience</a>
          <a href="#menu" className="underline-grow pb-1 transition hover:text-wine">Menu</a>
        </div>
        <button
          onClick={onStart}
          className="rounded-full border border-wine px-5 py-2.5 text-xs font-medium tracking-[0.2em] text-wine uppercase transition hover:bg-wine hover:text-paper"
        >
          Order now
        </button>
      </nav>
    </header>
  );
}

const MARQUEE = [
  "Margherita Pizza",
  "Chicken Biryani",
  "Paneer Butter Masala",
  "Masala Dosa",
  "Hakka Noodles",
  "Garlic Naan",
  "Gulab Jamun",
  "Mango Lassi",
];

export function Marquee() {
  const row = [...MARQUEE, ...MARQUEE];
  return (
    <div className="relative overflow-hidden border-y border-gold/40 bg-night py-5 text-gold-light">
      <div className="marquee flex w-max gap-12 whitespace-nowrap font-display text-3xl italic">
        {row.map((t, i) => (
          <span key={i} className="flex items-center gap-12">
            {t}
            <Star className="h-3 w-3 text-gold" />
          </span>
        ))}
      </div>
    </div>
  );
}

const STEPS = [
  {
    numeral: "I",
    Icon: IconChat,
    iconClass: "bounce-soft",
    title: "Your request",
    body: "Ask about a dish or simply say what you'd like: “two plates of biryani, please”. OCTIVIA understands natural language.",
  },
  {
    numeral: "II",
    Icon: IconLedger,
    iconClass: "wobble",
    title: "The pantry check",
    body: "Your order is checked against live stock. If we're short, you choose: take what's available, choose another dish, or leave it for today.",
  },
  {
    numeral: "III",
    Icon: IconPan,
    iconClass: "",
    title: "In the kitchen",
    body: "The chef prepares your dish. Should anything go wrong, you'll hear exactly why, and you can order again.",
  },
  {
    numeral: "IV",
    Icon: IconCloche,
    iconClass: "",
    title: "At your table",
    body: "Plated and served. Bon appétit. If a plate can't reach you, OCTIVIA lets you know straight away.",
  },
];

export function HowItWorks() {
  return (
    <section id="how" className="relative bg-paper py-28">
      <div className="mx-auto max-w-7xl px-6">
        <div className="mx-auto max-w-3xl text-center">
          <p className="text-xs tracking-[0.35em] text-wine uppercase">The experience</p>
          <h2 className="mt-5 font-display text-5xl leading-tight font-medium sm:text-6xl">
            From first word to <span className="text-wine italic">final course</span>
          </h2>
          <div className="ornament mx-auto mt-8 max-w-xs">
            <Star className="h-3 w-3" />
          </div>
        </div>

        <div className="mt-20 grid gap-px overflow-hidden rounded-sm border border-line bg-line md:grid-cols-2 lg:grid-cols-4">
          {STEPS.map(({ numeral, Icon, iconClass, title, body }) => (
            <article key={title} className="group relative bg-paper p-8 transition duration-500 hover:bg-canvas">
              <div className="flex items-start justify-between">
                <span className="font-display text-5xl font-medium text-gold/70 italic transition group-hover:text-wine">
                  {numeral}
                </span>
                <span className={`text-wine ${iconClass}`}>
                  {numeral === "III" ? (
                    <Icon className="h-10 w-10" flameClass="flicker" />
                  ) : numeral === "IV" ? (
                    <Icon className="h-10 w-10" lidClass="lift" />
                  ) : (
                    <Icon className="h-10 w-10" />
                  )}
                </span>
              </div>
              <h3 className="mt-10 font-display text-3xl font-semibold">{title}</h3>
              <p className="mt-3 text-sm leading-relaxed text-muted">{body}</p>
              <span className="absolute bottom-0 left-0 h-0.5 w-0 bg-wine transition-all duration-500 group-hover:w-full" />
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

export function Footer() {
  return (
    <footer className="bg-night py-16 text-center text-paper/60">
      <div className="ornament mx-auto max-w-sm">
        <Star className="h-3 w-3" />
      </div>
      <p className="mt-6 font-display text-4xl text-paper">RAAYS FOOD INC.</p>
      <p className="mt-3 text-xs tracking-[0.3em] text-gold uppercase">Orders graciously handled by OCTIVIA</p>
      <p className="mt-8 text-xs text-paper/35">LangGraph agent · FastAPI · Next.js</p>
    </footer>
  );
}
