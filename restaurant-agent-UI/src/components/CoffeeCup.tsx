// Animated hero illustration: a pot tilts, pours coffee, the cup fills with a
// moving wave, bubbles rise, steam appears and an "order ready" badge pops.
// One 8s loop, driven entirely by CSS (see globals.css, .cup-*).

function wave(y: number, amp = 7) {
  let d = `M0,${y} Q30,${y - amp} 60,${y}`;
  for (let x = 120; x <= 600; x += 60) d += ` T${x},${y}`;
  return `${d} V320 H0 Z`;
}

const BUBBLES = [
  { cx: 100, r: 3, delay: "0s" },
  { cx: 132, r: 2, delay: "0.7s" },
  { cx: 160, r: 3.5, delay: "1.3s" },
  { cx: 118, r: 2.5, delay: "1.9s" },
  { cx: 148, r: 2, delay: "2.4s" },
];

export function CoffeeCup({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 260 300" className={className} role="img" aria-label="A cup being filled with coffee">
      <defs>
        <linearGradient id="coffee" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#8a5232" />
          <stop offset="100%" stopColor="#3b1f12" />
        </linearGradient>
        <linearGradient id="cupBody" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor="#fffaf2" />
          <stop offset="70%" stopColor="#f3e4cf" />
          <stop offset="100%" stopColor="#d9c1a2" />
        </linearGradient>
        <linearGradient id="potBody" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#f0b56a" />
          <stop offset="100%" stopColor="#c47a2c" />
        </linearGradient>
        <clipPath id="cupInner">
          <path d="M67,115 H193 L180,230 Q178,244 163,244 H97 Q82,244 80,230 Z" />
        </clipPath>
      </defs>

      {/* saucer */}
      <ellipse cx="130" cy="262" rx="112" ry="16" fill="#000" opacity="0.25" />
      <ellipse cx="130" cy="254" rx="104" ry="13" fill="#f3e4cf" />
      <ellipse cx="130" cy="251" rx="70" ry="7" fill="#d9c1a2" />

      {/* handle */}
      <path d="M192,142 C238,138 240,204 184,210" fill="none" stroke="#f3e4cf" strokeWidth="13" strokeLinecap="round" />

      {/* cup body */}
      <path d="M60,110 H200 L186,232 Q184,250 166,250 H94 Q76,250 74,232 Z" fill="url(#cupBody)" />

      {/* pour stream (behind the liquid surface) */}
      <rect className="cup-pour" x="114" y="86" width="7" height="160" rx="3.5" fill="url(#coffee)" />

      {/* liquid */}
      <g clipPath="url(#cupInner)">
        <rect x="60" y="100" width="140" height="150" fill="#ead7bf" />
        <g className="cup-level">
          <g className="cup-wave-back">
            <path d={wave(124, 6)} fill="#5b331f" />
          </g>
          <g className="cup-wave-front">
            <path d={wave(128)} fill="url(#coffee)" />
          </g>
          {/* crema */}
          <g className="cup-wave-front" opacity="0.55">
            <path d={wave(128, 7)} fill="none" stroke="#d9a06b" strokeWidth="4" />
          </g>
          {BUBBLES.map((b) => (
            <circle
              key={b.cx}
              className="cup-bubble"
              cx={b.cx}
              cy="232"
              r={b.r}
              fill="#f5d2a8"
              style={{ animationDelay: b.delay }}
            />
          ))}
        </g>
      </g>

      {/* rim + shine */}
      <path d="M60,110 H200" stroke="#fffaf2" strokeWidth="5" strokeLinecap="round" />
      <path d="M80,128 L90,226" stroke="#fff" strokeWidth="5" strokeLinecap="round" opacity="0.55" />

      {/* steam, appears once full */}
      <g className="cup-steam-gate">
        {[108, 130, 152].map((x, i) => (
          <path
            key={x}
            className="cup-steam"
            style={{ animationDelay: `${i * 0.45}s` }}
            d={`M${x},96 C${x - 12},80 ${x + 12},70 ${x},54 C${x - 12},40 ${x + 10},30 ${x},16`}
            fill="none"
            stroke="#fff3e2"
            strokeWidth="5"
            strokeLinecap="round"
          />
        ))}
      </g>

      {/* pot: tilts to pour */}
      <g className="cup-pot">
        <path d="M30,40 Q30,20 60,20 Q90,20 90,40 L94,70 Q94,84 60,84 Q26,84 26,70 Z" fill="url(#potBody)" />
        <path d="M90,48 Q112,46 126,66 L120,71 Q108,58 92,62 Z" fill="#d98b3a" />
        <rect x="44" y="11" width="32" height="10" rx="5" fill="#5b331f" />
        <circle cx="60" cy="8" r="4.5" fill="#5b331f" />
        <path d="M30,36 Q6,40 13,62 Q18,74 29,70" fill="none" stroke="#c47a2c" strokeWidth="7" strokeLinecap="round" />
        <path d="M38,36 Q44,28 56,27" fill="none" stroke="#fff" strokeWidth="4" strokeLinecap="round" opacity="0.5" />
      </g>
    </svg>
  );
}

/** Tiny looping cup used as the agent avatar and the "thinking" indicator. */
export function MiniCup({ size = 28, light = false }: { size?: number; light?: boolean }) {
  const cup = light ? "#fffdf8" : "#f1eadc";
  const rim = light ? "#d9bf8c" : "#b08d57";
  return (
    <svg viewBox="0 0 40 40" width={size} height={size} aria-hidden>
      <defs>
        <clipPath id="miniInner">
          <path d="M9,14 H31 L28,32 Q27.5,35 24,35 H16 Q12.5,35 12,32 Z" />
        </clipPath>
      </defs>
      <path d="M30,18 C38,18 38,29 28,29" fill="none" stroke={rim} strokeWidth="2.5" />
      <path d="M8,13 H32 L29,33 Q28.5,37 24,37 H16 Q11.5,37 11,33 Z" fill={cup} stroke={rim} strokeWidth="1.5" />
      <g clipPath="url(#miniInner)">
        <rect className="mini-fill" x="6" y="14" width="28" height="24" fill="#6b3a22" />
      </g>
      <path className="mini-steam" d="M20,10 C17,7 23,5 20,1" fill="none" stroke={rim} strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}
