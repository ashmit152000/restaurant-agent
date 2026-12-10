"use client";

import { useCallback, useState } from "react";
import { useOctivia } from "@/hooks/useOctivia";
import { MiniCup } from "./CoffeeCup";
import { Hero } from "./Hero";
import { MenuSection } from "./MenuSection";
import { OctiviaChat } from "./OctiviaChat";
import { Footer, HowItWorks, Marquee, Navbar } from "./Sections";

export function AppShell() {
  const chat = useOctivia();
  const [open, setOpen] = useState(false);
  const [menuVersion, setMenuVersion] = useState(0);

  /** Open the chat. A prefilled order always starts a fresh session. */
  const openChat = useCallback(
    (prefill?: string) => {
      setOpen(true);
      if (prefill || !chat.sessionId || chat.ending) chat.start(prefill);
    },
    [chat],
  );

  const close = useCallback(() => {
    setOpen(false);
    setMenuVersion((v) => v + 1); // stock may have changed
  }, []);

  const redirectHome = useCallback(() => {
    setOpen(false);
    chat.reset();
    setMenuVersion((v) => v + 1);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [chat]);

  return (
    <>
      <Navbar onStart={() => openChat()} />
      <main className="flex-1">
        <Hero onStart={() => openChat()} />
        <Marquee />
        <HowItWorks />
        <MenuSection version={menuVersion} onOrder={(t) => openChat(t)} />
      </main>
      <Footer />

      {!open && (
        <button
          onClick={() => openChat()}
          className="pulse-ring fixed bottom-6 right-6 z-40 flex items-center gap-3 rounded-full border border-gold/50 bg-night py-2.5 pl-2.5 pr-6 text-paper shadow-[0_20px_40px_-15px_rgba(21,17,14,0.7)] transition hover:-translate-y-1"
        >
          <span className="grid h-9 w-9 place-items-center rounded-full border border-gold/50">
            <MiniCup size={22} />
          </span>
          <span className="text-xs font-medium tracking-[0.2em] uppercase">
            {chat.sessionId && !chat.ending ? "Back to your order" : "Order with OCTIVIA"}
          </span>
        </button>
      )}

      {open && (
        <OctiviaChat
          chat={chat}
          onClose={close}
          onNewOrder={() => {
            setMenuVersion((v) => v + 1);
            chat.start();
          }}
          onRedirectHome={redirectHome}
        />
      )}
    </>
  );
}
