"use client";

import { useCallback, useRef, useState } from "react";
import { api, ApiError, type MenuCard, type Option, type OrderView, type QuantityPrompt, type Turn } from "@/lib/api";
import { stageFor, type Stage } from "@/lib/status";

export type ChatMessage = {
  id: number;
  role: "agent" | "user" | "error";
  text: string;
};

export type Ending = null | "served" | "user" | "redirect";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const REPLY_GAP_MS = 750;
const STEP_GAP_MS = 520;

/** All chat state + actions. Every action is started from an event handler. */
export function useOctivia() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [options, setOptions] = useState<Option[]>([]);
  const [awaiting, setAwaiting] = useState<Turn["awaiting_input"]>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [order, setOrder] = useState<OrderView | null>(null);
  const [menuCards, setMenuCards] = useState<MenuCard[]>([]);
  const [quantityPrompt, setQuantityPrompt] = useState<QuantityPrompt | null>(null);
  const [stage, setStage] = useState<Stage>({ index: 0, tone: "active" });
  const [busy, setBusy] = useState(false); // waiting on the API
  const [typing, setTyping] = useState(false); // revealing replies one by one
  const [ending, setEnding] = useState<Ending>(null);

  const nextId = useRef(1);
  const generation = useRef(0); // bumps on reset, cancels in-flight reveals
  const stageRef = useRef<Stage>({ index: 0, tone: "active" });

  const push = useCallback((role: ChatMessage["role"], text: string) => {
    const id = nextId.current++;
    setMessages((m) => [...m, { id, role, text }]);
  }, []);

  const moveStage = useCallback(async (target: Stage, gen: number) => {
    // Walk the tracker forward one step at a time so a single turn that goes
    // confirm -> cook -> serve visibly animates through each stage.
    let cur = stageRef.current;
    while (target.index > cur.index && gen === generation.current) {
      cur = { index: cur.index + 1, tone: "active" };
      if (cur.index < target.index) {
        stageRef.current = cur;
        setStage(cur);
        await sleep(STEP_GAP_MS);
      }
    }
    if (gen !== generation.current) return;
    stageRef.current = target;
    setStage(target);
  }, []);

  const apply = useCallback(
    async (turn: Turn, gen: number) => {
      setSessionId(turn.session_id);
      setBusy(false);
      setTyping(true);
      const target = stageFor(turn.status);
      const stageAnim = target ? moveStage(target, gen) : Promise.resolve();
      for (let i = 0; i < turn.replies.length; i++) {
        if (gen !== generation.current) return;
        if (i > 0) await sleep(REPLY_GAP_MS);
        if (gen !== generation.current) return;
        push("agent", turn.replies[i]);
      }
      await stageAnim;
      if (gen !== generation.current) return;
      setTyping(false);
      setStatus(turn.status);
      setOrder(turn.order);
      setOptions(turn.options);
      setMenuCards(turn.menu_items ?? []);
      setQuantityPrompt(turn.quantity_prompt ?? null);
      setAwaiting(turn.awaiting_input);
      if (turn.session_ended) {
        setEnding(turn.redirect_to_home ? "redirect" : turn.status === "SERVED" ? "served" : "user");
      }
    },
    [moveStage, push],
  );

  const fail = useCallback(
    (err: unknown, gen: number) => {
      if (gen !== generation.current) return;
      setBusy(false);
      setTyping(false);
      push("error", err instanceof Error ? err.message : "Something went wrong in the kitchen.");
    },
    [push],
  );

  const reset = useCallback(() => {
    generation.current++;
    stageRef.current = { index: 0, tone: "active" };
    setSessionId(null);
    setMessages([]);
    setOptions([]);
    setAwaiting(null);
    setStatus(null);
    setOrder(null);
    setMenuCards([]);
    setQuantityPrompt(null);
    setStage(stageRef.current);
    setBusy(false);
    setTyping(false);
    setEnding(null);
  }, []);

  /** Start a fresh session; optional first order (e.g. from a menu card). */
  const start = useCallback(
    async (firstOrder?: string) => {
      reset();
      const gen = generation.current;
      if (firstOrder) push("user", firstOrder);
      setBusy(true);
      try {
        await apply(await api.startSession(firstOrder), gen);
      } catch (e) {
        fail(e, gen);
      }
    },
    [apply, fail, push, reset],
  );

  /** Send text (or an option id, shown to the user as its label). */
  const send = useCallback(
    async (message: string, display?: string) => {
      const text = message.trim();
      if (!text || busy || typing) return;
      if (!sessionId) return start(text);
      const gen = generation.current;
      push("user", display ?? text);
      setOptions([]);
      setMenuCards([]);
      setQuantityPrompt(null);
      setBusy(true);
      try {
        await apply(await api.send(sessionId, text), gen);
      } catch (e) {
        if (e instanceof ApiError && (e.status === 409 || e.status === 404)) {
          // Session expired or ended (e.g. backend restarted): start over with this order.
          return start(text);
        }
        fail(e, gen);
      }
    },
    [apply, busy, fail, push, sessionId, start, typing],
  );

  return {
    sessionId,
    messages,
    options,
    awaiting,
    status,
    order,
    menuCards,
    quantityPrompt,
    stage,
    busy,
    typing,
    ending,
    start,
    send,
    reset,
  };
}

export type Octivia = ReturnType<typeof useOctivia>;
