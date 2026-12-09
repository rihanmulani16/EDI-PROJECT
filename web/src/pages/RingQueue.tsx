/** Ring queue — ranked suspicious rings. Primary triage surface. */
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BankBadge, RiskBar, ShapeThumbnail, Skeleton } from "../components/atoms";
import { api, formatDuration, formatINR, shortToken, subscribeRings, type RingFilters } from "../lib/api";

export default function RingQueue() {
  const [filters, setFilters] = useState<RingFilters>({});
  const [liveNotice, setLiveNotice] = useState<string | null>(null);

  const { data, isLoading, refetch } = useQuery({
    queryKey: ["rings", filters],
    queryFn: () => api.rings(filters),
  });

  useEffect(() => {
    const stop = subscribeRings((ev) => {
      if (ev.type === "ring_created" || ev.type === "ring_updated") {
        setLiveNotice(ev.message);
        refetch();
      } else if (ev.type === "decision_recorded") {
        setLiveNotice(ev.message);
        refetch();
      }
    });
    return stop;
  }, [refetch]);

  return (
    <div>
      <div className="flex items-baseline gap-4 mb-1">
        <h1 className="font-news text-2xl glow-text">Ring queue</h1>
        <span className="text-sm text-ink-soft">
          Suspicious cross-bank mule rings, ranked by cross-institution risk. {data?.total ?? 0} open.
        </span>
      </div>
      <p className="text-xs text-ink-soft mb-4">
        Privacy: account identifiers are pseudonymous tokens — no raw PII crosses a bank boundary in this console.
      </p>

      <div className="flex flex-wrap items-center gap-2 mb-3">
        <select
          className="btn"
          aria-label="Filter by bank"
          value={filters.bank ?? ""}
          onChange={(e) => setFilters((f) => ({ ...f, bank: e.target.value || undefined }))}
        >
          <option value="">All banks</option>
          {["A", "B", "C", "D"].map((b) => (
            <option key={b} value={b}>
              Bank {b}
            </option>
          ))}
        </select>
        <select
          className="btn"
          aria-label="Filter by risk band"
          value={filters.risk_band ?? ""}
          onChange={(e) => setFilters((f) => ({ ...f, risk_band: e.target.value || undefined }))}
        >
          <option value="">All risk bands</option>
          <option value="critical">Critical</option>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={filters.cross_bank_only ?? false}
            onChange={(e) => setFilters((f) => ({ ...f, cross_bank_only: e.target.checked || undefined }))}
          />
          Cross-bank only
        </label>
        {liveNotice && (
          <span className="chip" style={{ borderColor: "var(--bank-A)" }} data-testid="live-notice">
            live · {liveNotice}
          </span>
        )}
      </div>

      <div className="data-surface tilt bracketed" style={{ overflowX: "auto" }}>
        <table className="queue-table" data-testid="ring-queue-table">
          <thead>
            <tr>
              <th>Rank</th>
              <th>Topology shape</th>
              <th>Ring</th>
              <th>Risk</th>
              <th>Banks</th>
              <th>Accounts</th>
              <th>Total flow</th>
              <th>Duration</th>
              <th>Recommendation</th>
            </tr>
          </thead>
          <tbody>
            {isLoading &&
              Array.from({ length: 4 }).map((_, i) => (
                <tr key={i}>
                  <td colSpan={9}>
                    <Skeleton h={18} />
                  </td>
                </tr>
              ))}
            {data?.rings.map((r) => (
              <tr key={r.ring_id} data-testid="ring-row">
                <td className="tnum text-ink-soft">{r.rank}</td>
                <td>
                  <ShapeThumbnail topology={r.topology} />
                </td>
                <td style={{ maxWidth: 320 }}>
                  <Link to={`/rings/${r.ring_id}`} className="underline font-medium" data-testid={`ring-link-${r.ring_id}`}>
                    {r.summary}
                  </Link>
                  <div className="text-xs text-ink-soft mono-token">{r.ring_id}</div>
                </td>
                <td>
                  <RiskBar score={r.ring_risk} />
                </td>
                <td>
                  <div className="flex flex-wrap gap-1">
                    {r.bank_ids.map((b) => (
                      <BankBadge key={b} bank={b} />
                    ))}
                  </div>
                </td>
                <td className="tnum">{r.member_count}</td>
                <td className="tnum">{formatINR(r.total_flow_paise)}</td>
                <td className="tnum">{formatDuration(r.duration_sec)}</td>
                <td>
                  <span className="chip">{r.recommended_action.replaceAll("_", " ")}</span>
                </td>
              </tr>
            ))}
            {data && data.rings.length === 0 && (
              <tr>
                <td colSpan={9} className="text-sm text-ink-soft p-6">
                  No rings match these filters. Inject a labelled ring from the Simulate console to exercise the queue.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
