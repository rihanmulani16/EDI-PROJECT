/** Cases page — 220 confirmed/false-positive/escalated records with search. */
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { ShapeThumbnail, Skeleton } from "../components/atoms";
import { api, formatINR } from "../lib/api";

export default function CasesPage() {
  const [label, setLabel] = useState<string>("");
  const [q, setQ] = useState("");
  const { data, isLoading } = useQuery({
    queryKey: ["cases", label, q],
    queryFn: () => api.cases({ label: label || undefined, q: q || undefined }),
  });

  return (
    <div>
      <h1 className="font-news text-2xl glow-text">Closed cases</h1>
      <p className="text-sm text-ink-soft mb-3">
        220 closed investigations powering the RAG similarity index. Every card carries the decision label, outcome
        action and the analyst's full reason text.
      </p>

      <div className="flex flex-wrap items-center gap-2 mb-4">
        <input
          className="btn"
          style={{ minWidth: 280 }}
          placeholder="Search reason text or shape…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          aria-label="Search cases"
        />
        <select className="btn" value={label} onChange={(e) => setLabel(e.target.value)} aria-label="Filter by label">
          <option value="">All labels</option>
          <option value="confirmed_mule">Confirmed mule</option>
          <option value="false_positive">False positive</option>
          <option value="escalated_pending">Escalated pending</option>
        </select>
        {data && (
          <div className="flex gap-2 text-xs">
            <span className="chip tnum">confirmed {data.label_counts.confirmed_mule}</span>
            <span className="chip tnum">false positive {data.label_counts.false_positive}</span>
            <span className="chip tnum">escalated {data.label_counts.escalated_pending}</span>
          </div>
        )}
      </div>

      <div className="grid gap-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
        {isLoading &&
          Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} h={140} />)}
        {data?.cases.map((c) => (
          <article key={c.case_id} className="data-surface tilt p-4" data-testid="case-card">
            <div className="flex items-center gap-2">
              <span
                className="chip"
                style={{
                  borderColor:
                    c.label === "confirmed_mule" ? "var(--alert)" : c.label === "false_positive" ? "var(--safe)" : "var(--caution)",
                }}
              >
                {c.label.replaceAll("_", " ")}
              </span>
              <span className="chip">{c.outcome_action.replaceAll("_", " ")}</span>
              <span className="text-xs text-ink-soft tnum ml-auto">
                risk {c.ring_risk}/100 · {formatINR(c.total_flow_paise)} · {c.banks_spanned} banks
              </span>
            </div>
            <div className="flex items-start gap-3 mt-2">
              <ShapeThumbnail topology={c.topology} size={84} />
              <div>
                <p className="newsreader text-sm">{c.shape_summary}</p>
                <p className="text-xs text-ink-soft mt-1">
                  {c.top_reason_types.map((t) => t.toLowerCase().replaceAll("_", " ")).join(" · ")}
                </p>
              </div>
            </div>
            <p className="text-xs mt-2">{c.reason_text}</p>
            <div className="text-xs text-ink-soft tnum mt-2">
              decided by {c.decided_by} · {c.decided_at}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
