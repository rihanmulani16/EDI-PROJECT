/** Grounded narrative — every sentence carries its evidence citations;
 *  validated-by-server badge and provider attribution are always shown. */
import type { Narrative, Reason } from "../lib/api";
import { evidenceValue } from "./EvidencePanel";

export default function NarrativePanel({ narrative, reasons }: { narrative: Narrative; reasons: Reason[] }) {
  const evidenceById = new Map(reasons.flatMap((r) => r.evidence.map((e) => [e.evidence_id, e] as const)));

  return (
    <div className="data-surface tilt p-4">
      <div className="flex items-center gap-2 mb-2">
        <h3 className="text-sm font-medium">Grounded narrative</h3>
        <span
          className="chip"
          style={{ color: narrative.validated ? "var(--safe)" : "var(--alert)" }}
          title={
            narrative.validated
              ? "Every number in this narrative is derived from a cited evidence record."
              : "Narrative failed validation and was replaced by the template fallback."
          }
          data-testid="narrative-validity"
        >
          {narrative.validated ? "validated against evidence" : "unvalidated — check citations"}
        </span>
      </div>
      <div className="newsreader" data-testid="narrative-body">
        {narrative.sentences.map((s, i) => {
          const missing = s.cites.filter((c) => !evidenceById.has(c));
          return (
            <p key={i} className="mb-2">
              {s.sentence}{" "}
              {s.cites.map((c) => {
                const ev = evidenceById.get(c);
                return (
                  <sup key={c}>
                    <span
                      className="chip tnum"
                      style={{ marginInline: 2 }}
                      title={ev ? `${ev.metric} = ${evidenceValue(ev)} (${ev.source.replaceAll("_", " ")})` : `missing evidence ${c}`}
                    >
                      {ev ? evidenceValue(ev) : "unverified"}
                      {missing.includes(c) ? " ⚠" : ""}
                    </span>
                  </sup>
                );
              })}
            </p>
          );
        })}
      </div>
      <div className="narrative-attribution" data-testid="narrative-attribution">
        {narrative.attribution_label}
        {narrative.fallback_used ? " · template fallback used" : ""}
      </div>
    </div>
  );
}
