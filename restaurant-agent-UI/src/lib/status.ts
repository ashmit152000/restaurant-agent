// Maps backend status codes onto the 4-step order tracker.

export type Tone = "active" | "warn" | "fail" | "done";
export type Stage = { index: number; tone: Tone };

export const STEPS = [
  { key: "order", label: "Order", icon: "📝" },
  { key: "confirm", label: "Confirm", icon: "📋" },
  { key: "cook", label: "Cook", icon: "🍳" },
  { key: "serve", label: "Serve", icon: "🛎️" },
] as const;

const MAP: Record<string, Stage> = {
  AWAITING_ORDER: { index: 0, tone: "active" },
  OUT_OF_SCOPE: { index: 0, tone: "active" },
  REQUEST_UNCLEAR: { index: 0, tone: "active" },
  GREETED: { index: 0, tone: "active" },
  ORDER_INCOMPLETE: { index: 0, tone: "active" },
  NEW_ORDER_REQUESTED: { index: 0, tone: "active" },
  ORDER_EXTRACTED: { index: 1, tone: "active" },
  ORDER_PARTIALLY_AVAILABLE: { index: 1, tone: "warn" },
  ORDER_NOT_AVAILABLE: { index: 1, tone: "fail" },
  ORDER_RETRY_LIMIT_REACHED: { index: 1, tone: "fail" },
  ORDER_AVAILABLE: { index: 2, tone: "active" },
  PARTIAL_ACCEPTED: { index: 2, tone: "active" },
  COOKED: { index: 3, tone: "active" },
  COOK_FAILED: { index: 2, tone: "fail" },
  COOK_RETRY_LIMIT_REACHED: { index: 2, tone: "fail" },
  SERVED: { index: 4, tone: "done" },
  SERVE_FAILED: { index: 3, tone: "fail" },
  SERVE_RETRY_LIMIT_REACHED: { index: 3, tone: "fail" },
};

/** Stage for a status, or null when the status shouldn't move the tracker
 * (e.g. DECISION_UNCLEAR, SESSION_ENDED_BY_USER). */
export function stageFor(status: string | null | undefined): Stage | null {
  return status ? (MAP[status] ?? null) : null;
}

export const CATEGORY_EMOJI: Record<string, string> = {
  Pizza: "🍕",
  Rice: "🍛",
  Curry: "🍲",
  "South Indian": "🥞",
  Chinese: "🍜",
  Burgers: "🍔",
  Breads: "🫓",
  Desserts: "🍮",
  Beverages: "🥭",
  Continental: "🐟",
};

export const rupees = (n: number | null | undefined) =>
  n == null ? "" : `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
