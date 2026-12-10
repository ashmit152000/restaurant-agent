// Thin line icons in the house style (stroke = currentColor).

type P = { className?: string };
const base = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.4,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

export const IconChat = ({ className }: P) => (
  <svg viewBox="0 0 32 32" className={className} {...base} aria-hidden>
    <path d="M5 8.5A3.5 3.5 0 0 1 8.5 5h15A3.5 3.5 0 0 1 27 8.5v9a3.5 3.5 0 0 1-3.5 3.5H14l-6 5v-5h0.5A3.5 3.5 0 0 1 5 17.5z" />
    <circle cx="11" cy="13" r="0.9" fill="currentColor" />
    <circle cx="16" cy="13" r="0.9" fill="currentColor" />
    <circle cx="21" cy="13" r="0.9" fill="currentColor" />
  </svg>
);

export const IconLedger = ({ className }: P) => (
  <svg viewBox="0 0 32 32" className={className} {...base} aria-hidden>
    <rect x="7" y="5" width="18" height="23" rx="2" />
    <path d="M12 5V3.5h8V5" />
    <path d="M11 12h10M11 16.5h10M11 21h5" />
    <path d="m18.5 21 1.7 1.7 3.3-3.7" />
  </svg>
);

export const IconPan = ({ className, flameClass = "" }: P & { flameClass?: string }) => (
  <svg viewBox="0 0 32 32" className={className} {...base} aria-hidden>
    <path d="M4 15h18v2a6 6 0 0 1-6 6h-6a6 6 0 0 1-6-6z" />
    <path d="M22 16h6" />
    <g className={flameClass}>
      <path d="M10 27c-1.2-1.1-1-2.5 0-3.5.3 1 1 1.3 1.6.8.5-.5.3-1.5 1.4-2.3-.1 1.4 1.6 2 1.6 3.6 0 .7-.3 1.1-.6 1.4" />
    </g>
    <path d="M11 11c0-1.5 1.5-1.5 1.5-3M15 11c0-1.5 1.5-1.5 1.5-3" opacity="0.6" />
  </svg>
);

export const IconCloche = ({ className, lidClass = "" }: P & { lidClass?: string }) => (
  <svg viewBox="0 0 32 32" className={className} {...base} aria-hidden>
    <path d="M3 24h26" />
    <g className={lidClass} style={{ transformBox: "fill-box", transformOrigin: "left bottom" }}>
      <path d="M5 22a11 11 0 0 1 22 0z" />
      <path d="M16 11V9.5M14.5 9.5h3" />
    </g>
  </svg>
);

export const IconLeaf = ({ className }: P) => (
  <svg viewBox="0 0 24 24" className={className} {...base} aria-hidden>
    <path d="M5 19c0-8 5-13 14-14-1 9-6 14-14 14z" />
    <path d="M5 19 13 11" />
  </svg>
);

export const Star = ({ className, style }: P & { style?: React.CSSProperties }) => (
  <svg viewBox="0 0 24 24" className={className} style={style} aria-hidden>
    <path d="M12 2l1.6 6.9L20 12l-6.4 3.1L12 22l-1.6-6.9L4 12l6.4-3.1z" fill="currentColor" />
  </svg>
);
