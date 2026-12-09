/** Evidence panel — grouped by ReasonType, each item links to a cited fact.
 *  "Show on graph" focuses the cited token on the transaction graph. */
import type { EvidenceItem, Reason } from "../lib/api";
import { formatDuration, formatINR, shortToken } from "../lib/api";
import { useConsoleStore } from "../store/useConsoleStore";

export function evidenceValue(e: EvidenceItem): string {
  switch (e.unit) {
    case "paise":
      return formatINR(Number(e.value));
    case "sec":
      return formatDuration(Number(e.value));
    case "ratio":
      return `${(Number(e.value) * 100).toFixed(1)}%`;
    case "percent":
      return `${Number(e.value).toFixed(1)}%`;
    case "count":
      return `${e.value}`;
    case "score":
      return Number(e.value).toFixed(2);
    default:
      return String(e.value);
  }
}

export default function EvidencePanel({
  reasons,
  onSelectEvidence,
}: {
  reasons: Reason[];
  onSelectEvidence?: (e: EvidenceItem) => void;
}) {
  const { highlightedReasonId, setReason, requestGraphFocus, setEdge, selectedEdgeId } = useConsoleStore();

  return (
    <div className="data-surface tilt p-4">
      <h3 className="text-sm font-medium mb-1">Why this ring was scored</h3>
      <p className="text-xs text-ink-soft mb-3">
        Reason types ranked by weight. Every number below comes from a cited evidence record — select one to focus the
        graph.
      </p>
      <div className="flex flex-col gap-3">
        {reasons.map((r) => {
          const open = highlightedReasonId === r.reason_id;
          return (
            <div
              key={r.reason_id}
              style={{ borderTop: "var(--hairline)", paddingTop: 8 }}
              data-testid={`reason-${r.reason_type}`}
            >
              <button
                className="w-full text-left"
                onClick={() => setReason(open ? null : r.reason_id)}
                aria-expanded={open}
              >
                <div className="flex items-baseline gap-2">
                  <span className="text-sm">{r.headline}</span>
                  <span className="text-xs text-ink-soft tnum ml-auto">{(r.weight * 100).toFixed(0)}% weight</span>
                </div>
                <div className="text-xs text-ink-soft mt-0.5">
                  {r.reason_type.toLowerCase().replaceAll("_", " ")}
                </div>
              </button>
              <ul className="mt-2 flex flex-col gap-1">
                {r.evidence.map((e) => (
                  <li key={e.evidence_id} className="flex items-center gap-2 text-xs" data-testid={`evidence-${e.metric}`}>
                    <span className="chip tnum" data-testid="evidence-value">
                      {evidenceValue(e)}
                    </span>
                    <span className="text-ink-soft">
                      {e.metric}
                      {e.subject_token ? ` · ${shortToken(e.subject_token)}` : ""}
                      {e.bank_id ? ` · bank ${e.bank_id}` : ""}
                    </span>
                    <span className="text-ink-soft">({e.source.replaceAll("_", " ")})</span>
                    {e.subject_token && (
                      <button
                        className="btn ml-auto"
                        style={{ padding: "1px 8px", fontSize: 11 }}
                        onClick={() => {
                          setReason(r.reason_id);
                          requestGraphFocus(e.subject_token!);
                          onSelectEvidence?.(e);
                        }}
                        aria-label={`Show ${e.metric} on graph`}
                      >
                        Show on graph
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </div>
  );
}
