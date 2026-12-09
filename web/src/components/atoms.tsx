import { bankColor } from "../lib/api";

export function BankBadge({ bank, name }: { bank: string; name?: string }) {
  return (
    <span
      className="chip"
      title={`Bank ${bank}${name ? ` — ${name}` : ""}`}
      style={{ borderColor: `color-mix(in srgb, ${bankColor(bank)} 45%, transparent)` }}
    >
      <span className="bank-dot" style={{ background: bankColor(bank), color: bankColor(bank) }} />
      {name ? `${name} · Bank ${bank}` : `Bank ${bank}`}
    </span>
  );
}

export function RiskBar({ score, label = "ring risk" }: { score: number; label?: string }) {
  const color = score >= 80 ? "var(--alert)" : score >= 60 ? "var(--caution)" : "var(--safe)";
  const glow = score >= 80 ? "var(--glow-alert)" : score >= 60 ? "rgba(255,176,32,0.3)" : "var(--glow-safe)";
  return (
    <div style={{ width: "80px" }} aria-label={`${label} ${score} out of 100`}>
      <div className="risk-track">
        <div
          className="risk-fill"
          style={{
            width: `${score}%`,
            background: `linear-gradient(90deg, ${color}, color-mix(in srgb, ${color} 55%, #fff))`,
            boxShadow: `0 0 12px ${glow}`,
          }}
        />
      </div>
      <div className="risk-score text-xs mt-1 tnum" style={{ color, textShadow: `0 0 10px ${glow}` }}>
        {score}/100
      </div>
    </div>
  );
}

export function RiskDot({ band }: { band: string }) {
  const color = band === "critical" ? "var(--alert)" : band === "high" ? "var(--caution)" : "var(--safe)";
  return <span className="bank-dot" style={{ background: color, color }} aria-label={`risk band ${band}`} />;
}

export function Skeleton({ h = 14, w = "100%", mt = 0 }: { h?: number; w?: number | string; mt?: number }) {
  return <div className="skeleton" style={{ height: h, width: w, marginTop: mt }} aria-hidden />;
}

export function ShapeThumbnail({
  topology,
  size = 72,
}: {
  topology: string | undefined;
  size?: number;
}) {
  // Minimal 3-6 node/edge SVG shape matching the ring topology signature
  const stroke = "var(--neon)";
  const shapes: Record<string, React.ReactNode> = {
    chain: (
      <g>
        <line x1="10" y1="20" x2="26" y2="20" stroke={stroke} strokeWidth="1.4" />
        <line x1="26" y1="20" x2="42" y2="20" stroke={stroke} strokeWidth="1.4" />
        <line x1="42" y1="20" x2="58" y2="20" stroke={stroke} strokeWidth="1.4" />
        <circle cx="10" cy="20" r="4" fill={stroke} />
        <circle cx="26" cy="20" r="4" fill={stroke} />
        <circle cx="42" cy="20" r="4" fill={stroke} />
        <circle cx="58" cy="20" r="4" fill={stroke} />
      </g>
    ),
    fan_out: (
      <g>
        <line x1="10" y1="20" x2="46" y2="8" stroke={stroke} strokeWidth="1.4" />
        <line x1="10" y1="20" x2="46" y2="20" stroke={stroke} strokeWidth="1.4" />
        <line x1="10" y1="20" x2="46" y2="32" stroke={stroke} strokeWidth="1.4" />
        <circle cx="10" cy="20" r="4" fill={stroke} />
        <circle cx="46" cy="8" r="4" fill={stroke} />
        <circle cx="46" cy="20" r="4" fill={stroke} />
        <circle cx="46" cy="32" r="4" fill={stroke} />
      </g>
    ),
    scatter_gather: (
      <g>
        <line x1="10" y1="10" x2="34" y2="20" stroke={stroke} strokeWidth="1.4" />
        <line x1="10" y1="30" x2="34" y2="20" stroke={stroke} strokeWidth="1.4" />
        <line x1="34" y1="20" x2="58" y2="10" stroke={stroke} strokeWidth="1.4" />
        <line x1="34" y1="20" x2="58" y2="30" stroke={stroke} strokeWidth="1.4" />
        <circle cx="10" cy="10" r="4" fill={stroke} />
        <circle cx="10" cy="30" r="4" fill={stroke} />
        <circle cx="34" cy="20" r="4" fill={stroke} />
        <circle cx="58" cy="10" r="4" fill={stroke} />
        <circle cx="58" cy="30" r="4" fill={stroke} />
      </g>
    ),
    cycle: (
      <g>
        <circle cx="18" cy="12" r="4" fill={stroke} />
        <circle cx="44" cy="12" r="4" fill={stroke} />
        <circle cx="31" cy="32" r="4" fill={stroke} />
        <line x1="21" y1="13" x2="40" y2="13" stroke={stroke} strokeWidth="1.4" />
        <line x1="42" y1="15" x2="34" y2="28" stroke={stroke} strokeWidth="1.4" />
        <line x1="28" y1="28" x2="19" y2="16" stroke={stroke} strokeWidth="1.4" />
      </g>
    ),
  };
  return (
    <svg
      width={size}
      height={(size * 40) / 68}
      viewBox="0 0 68 40"
      aria-label={`${topology ?? "ring"} topology shape`}
      style={{ filter: "drop-shadow(0 0 6px rgba(0,224,255,0.45))" }}
    >
      {shapes[topology ?? "chain"] ?? shapes.chain}
    </svg>
  );
}
