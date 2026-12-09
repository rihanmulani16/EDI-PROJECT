/** ExplainTree — two tree visualizations for the explainability workbench.
 *
 *  1. RiskTree: how the ring risk score decomposes over the six parametric
 *     risk_components with their fixed contract weights
 *     (ring_risk = 100 * Σ weight_i · component_i).
 *
 *  2. ReasonsTree: GNNExplainer/SHAP-fused reason types branching into the
 *     citation-addressable evidence items that support each reason. */
import type { components } from "../types/api.generated";

export type RiskComponents = components["schemas"]["RiskComponents"];
export type Reason = components["schemas"]["Reason"];

/** Contract-fixed decomposition weights (contract/openapi.yaml RiskComponents). */
export const RISK_WEIGHTS: { key: keyof RiskComponents; label: string; weight: number }[] = [
  { key: "pass_through", label: "Pass-through forwarding", weight: 0.25 },
  { key: "velocity", label: "Velocity burst", weight: 0.2 },
  { key: "cross_bank_spread", label: "Cross-bank spread", weight: 0.2 },
  { key: "amount_concentration", label: "Amount concentration", weight: 0.15 },
  { key: "device_correlation", label: "Device correlation", weight: 0.1 },
  { key: "topology_match", label: "Topology match", weight: 0.1 },
];

function formatEvidenceValue(value: number | string, unit: string): string {
  if (typeof value === "string") return value;
  if (unit === "sec") return `${(value / 60).toFixed(value % 60 === 0 ? 0 : 1)} min`;
  if (unit === "paise") return `₹${(value / 100).toLocaleString("en-IN")}`;
  if (unit === "ratio") return `${(value * 100).toFixed(1)}%`;
  return `${value}${unit === "percent" ? "%" : unit === "none" ? "" : ` ${unit}`}`;
}

export function RiskTree({ components: rc, ringRisk }: { components: RiskComponents; ringRisk: number }) {
  const rows = RISK_WEIGHTS.map((w) => ({
    ...w,
    score: rc[w.key],
    contribution: w.weight * rc[w.key] * 100,
  })).sort((a, b) => b.contribution - a.contribution);

  return (
    <div data-testid="risk-tree">
      {/* root */}
      <div
        className="data-surface bracketed"
        style={{ padding: "10px 14px", display: "inline-flex", alignItems: "baseline", gap: 10 }}
      >
        <span className="text-sm" style={{ color: "var(--ink-soft)" }}>
          ring risk
        </span>
        <span className="ring-risk text-xl tnum font-medium" style={{ color: ringRisk >= 80 ? "var(--alert)" : "var(--ink)" }}>
          {ringRisk}/100
        </span>
        <span className="mono-token text-xs">= Σ weight × component × 100</span>
      </div>

      {/* branches */}
      <div style={{ marginTop: 14 }} className="flex flex-col gap-3">
        {rows.map((r) => (
          <div key={r.key} className="flex items-center gap-3">
            {/* dendrogram link */}
            <svg width="34" height="40" aria-hidden>
              <path
                d="M2,0 C2,20 32,20 32,40"
                fill="none"
                stroke="var(--neon-dim)"
                strokeWidth="1.5"
                strokeDasharray="4 3"
              />
              <circle cx="32" cy="38" r="3" fill="var(--neon)" />
            </svg>
            <div className="flex-1">
              <div className="flex items-baseline justify-between">
                <span className="text-sm">{r.label}</span>
                <span className="mono-token text-xs">
                  {r.weight.toFixed(2)} × {r.score.toFixed(2)} ={" "}
                  <b className="tnum" style={{ color: "var(--neon)" }}>
                    {r.contribution.toFixed(1)} pts
                  </b>
                </span>
              </div>
              <div className="risk-track" style={{ marginTop: 5 }}>
                <div
                  className="risk-fill"
                  style={{
                    width: `${(r.contribution / 25) * 100}%`,
                    background: `linear-gradient(90deg, var(--neon), color-mix(in srgb, var(--neon) 55%, #7A5BB5))`,
                    boxShadow: "0 0 8px var(--glow-neon)",
                  }}
                />
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ReasonsTree({ reasons }: { reasons: Reason[] }) {
  return (
    <div data-testid="reasons-tree" className="flex flex-col gap-4">
      {reasons.map((r) => (
        <div key={r.reason_id}>
          {/* reason node */}
          <div className="flex items-center gap-2">
            <svg width="26" height="26" aria-hidden>
              <rect x="4" y="4" width="18" height="18" rx="3" fill="none" stroke="var(--neon)" strokeWidth="1.6" />
              <rect x="9" y="9" width="8" height="8" rx="1.5" fill="var(--neon)" />
            </svg>
            <span className="chip" data-testid={`reason-${r.reason_type}`}>
              {r.reason_type}
            </span>
            <span className="text-sm">{r.headline}</span>
            <span className="tnum text-xs ml-auto" style={{ color: "var(--ink-soft)" }}>
              weight {r.weight.toFixed(2)}
            </span>
          </div>
          {/* evidence leaves */}
          <div style={{ marginLeft: 13, borderLeft: "1px dashed var(--neon-dim)", paddingLeft: 20 }}>
            {r.evidence.map((e) => (
              <div key={e.evidence_id} className="flex items-center gap-2 py-1.5">
                <svg width="18" height="18" aria-hidden>
                  <path d="M2,9 L8,9 M8,9 L16,3 M8,9 L16,15" fill="none" stroke="var(--ink-soft)" strokeWidth="1.2" />
                </svg>
                <span className="mono-token text-xs" style={{ color: "var(--ink)" }}>
                  {e.metric}
                </span>
                <span className="tnum text-sm" data-testid="evidence-value">
                  {formatEvidenceValue(e.value, e.unit)}
                </span>
                <span className="chip" style={{ fontSize: 10 }}>
                  {e.source}
                </span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
