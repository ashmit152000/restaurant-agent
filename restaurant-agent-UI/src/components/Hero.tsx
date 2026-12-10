"use client";

import { useEffect, useRef, useState } from "react";
import { CoffeeCup } from "./CoffeeCup";
import { Star } from "./Icons";

// Synced with the 8s cup loop: 5 steps x 1.6s.
const PREP_STEPS = [
  "Taking your order",
  "Checking the pantry",
  "The chef is cooking",
  "Plating with care",
  "Served at your table",
];

const RING_TEXT = "FRESHLY PREPARED · SERVED WITH CARE · RAAYS FOOD INC. · FRESHLY PREPARED · SERVED WITH CARE · RAAYS FOOD INC. · ";
// Circumference of the r=182 ring: the text is stretched to fit it exactly, so it never overlaps.
const RING_LENGTH = Math.round(2 * Math.PI * 182) - 6;

const SPARKLES = [
  { cls: "left-[6%] top-[14%] h-3 w-3", delay: "0s" },
  { cls: "right-[8%] top-[22%] h-2.5 w-2.5", delay: "1.1s" },
  { cls: "left-[12%] bottom-[18%] h-2 w-2", delay: "2s" },
  { cls: "right-[4%] bottom-[28%] h-3.5 w-3.5", delay: "0.6s" },
];

export function Hero({ onStart }: { onStart: () => void }) {
  const [step, setStep] = useState(0);
  // Start of the current 8s cup loop; reset by the progress bar's animation events
  // so the ticket text stays in sync with the CSS animation.
  const loopStart = useRef(0);

  useEffect(() => {
    loopStart.current = performance.now();
    const t = setInterval(() => {
      const elapsed = performance.now() - loopStart.current;
      setStep(Math.min(PREP_STEPS.length - 1, Math.floor(elapsed / 1600)));
    }, 200);
    return () => clearInterval(t);
  }, []);

  const syncLoop = () => {
    loopStart.current = performance.now();
    setStep(0);
  };

  return (
    <section id="top" className="paper relative overflow-hidden pt-32 pb-24 lg:pt-36 lg:pb-32">
      <div aria-hidden className="noise pointer-events-none absolute inset-0 opacity-[0.05] mix-blend-multiply" />

      <div className="relative mx-auto grid max-w-7xl items-center gap-16 px-6 lg:grid-cols-[1.05fr_1fr]">
        {/* copy */}
        <div>
          <p className="rise flex items-center gap-3 text-xs font-medium tracking-[0.35em] text-wine uppercase">
            <span className="h-px w-10 bg-gold" />
            Fine food · ordered by AI
          </p>

          <h1 className="rise mt-7 font-display text-6xl leading-[0.95] font-medium tracking-tight text-ink [animation-delay:120ms] sm:text-7xl lg:text-[5.6rem]">
            Exceptional food,
            <br />
            <span className="shimmer-text italic">effortlessly</span> ordered.
          </h1>

          <p className="rise mt-8 max-w-lg text-lg leading-relaxed text-muted [animation-delay:240ms]">
            Meet <span className="font-semibold text-ink">OCTIVIA</span>, the maître d&apos; of{" "}
            <span className="font-semibold text-ink">RAAYS FOOD INC.</span> Ask about any dish, check what&apos;s fresh
            today, and place your order in conversation. OCTIVIA follows your plate from the kitchen to your table.
          </p>

          <div className="rise mt-10 flex flex-wrap items-center gap-4 [animation-delay:360ms]">
            <button
              onClick={onStart}
              className="group relative inline-flex items-center gap-3 overflow-hidden rounded-full bg-wine px-8 py-4 text-sm font-medium tracking-[0.15em] text-paper uppercase shadow-[0_18px_40px_-18px] shadow-wine transition hover:bg-wine-dark"
            >
              <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/25 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
              Start your order
              <span className="transition-transform group-hover:translate-x-1">→</span>
            </button>
            <a
              href="#menu"
              className="rounded-full border border-ink/20 px-8 py-4 text-sm font-medium tracking-[0.15em] text-ink uppercase transition hover:border-wine hover:text-wine"
            >
              View the menu
            </a>
          </div>

          <dl className="rise mt-14 grid max-w-lg grid-cols-3 divide-x divide-line border-y border-line py-5 [animation-delay:480ms]">
            {[
              ["Live", "stock check"],
              ["4-step", "order tracking"],
              ["Natural", "conversation"],
            ].map(([a, b]) => (
              <div key={a} className="px-4 first:pl-0">
                <dt className="font-display text-2xl font-semibold text-wine italic">{a}</dt>
                <dd className="mt-0.5 text-xs tracking-wider text-muted uppercase">{b}</dd>
              </div>
            ))}
          </dl>
        </div>

        {/* medallion */}
        <div className="relative mx-auto w-full max-w-[30rem]">
          {SPARKLES.map((s) => (
            <Star
              key={s.cls}
              className={`sparkle absolute text-gold ${s.cls}`}
              style={{ animationDelay: s.delay }}
            />
          ))}

          <div className="relative aspect-square">
            {/* rotating lettering */}
            <svg viewBox="0 0 400 400" className="spin-slow absolute inset-0 h-full w-full text-gold" aria-hidden>
              <defs>
                <path id="ring" d="M200,200 m-182,0 a182,182 0 1,1 364,0 a182,182 0 1,1 -364,0" />
              </defs>
              <text fontSize="12.5" fill="currentColor">
                <textPath href="#ring" textLength={RING_LENGTH} lengthAdjust="spacing">
                  {RING_TEXT}
                </textPath>
              </text>
            </svg>
            {/* plate */}
            <div className="absolute inset-[9%] rounded-full bg-gradient-to-b from-gold-light via-gold to-[#8a6a3c] p-[3px] shadow-[0_40px_80px_-30px_rgba(31,26,22,0.6)]">
              <div className="relative h-full w-full overflow-hidden rounded-full bg-night">
                <div className="absolute inset-3 rounded-full border border-gold/30" />
                <div className="absolute inset-0 bg-[radial-gradient(circle_at_50%_35%,rgba(217,191,140,0.18),transparent_60%)]" />
                <CoffeeCup className="absolute inset-[16%] drop-shadow-[0_20px_25px_rgba(0,0,0,0.6)]" />
                <span className="cup-ready absolute left-[34%] top-[13%] rounded-full border border-gold/60 bg-night/80 px-3 py-1 text-[10px] font-medium tracking-[0.25em] text-gold-light uppercase">
                  Order ready
                </span>
              </div>
            </div>
          </div>

          {/* order ticket */}
          <div className="relative -mt-10 ml-auto w-[78%] rotate-[-1.5deg] rounded-sm bg-paper px-6 pt-5 pb-4 shadow-[0_25px_50px_-20px_rgba(31,26,22,0.45)] ring-1 ring-line sm:-mt-14">
            <div className="flex items-center justify-between text-[10px] tracking-[0.3em] text-muted uppercase">
              <span>Now preparing</span>
              <span className="font-mono tracking-normal text-wine">No. 0427</span>
            </div>
            <div className="relative mt-2 h-8 overflow-hidden">
              {PREP_STEPS.map((text, i) => (
                <p
                  key={text}
                  className="absolute inset-0 flex items-center font-display text-2xl text-ink italic transition-all duration-500"
                  style={{ transform: `translateY(${(i - step) * 110}%)`, opacity: i === step ? 1 : 0 }}
                >
                  {text}
                  {i < PREP_STEPS.length - 1 && (
                    <span className="typing ml-2 inline-flex gap-1">
                      <span className="h-1 w-1 rounded-full bg-wine" />
                      <span className="h-1 w-1 rounded-full bg-wine" />
                      <span className="h-1 w-1 rounded-full bg-wine" />
                    </span>
                  )}
                </p>
              ))}
            </div>
            <div className="mt-3 h-px overflow-hidden bg-line">
              <div onAnimationStart={syncLoop} onAnimationIteration={syncLoop} className="cup-progress h-full bg-wine" />
            </div>
            <div className="mt-2 flex justify-between">
              {PREP_STEPS.map((text, i) => (
                <span
                  key={text}
                  className={`h-1.5 w-1.5 rounded-full transition-colors duration-500 ${i <= step ? "bg-wine" : "bg-line"}`}
                />
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
