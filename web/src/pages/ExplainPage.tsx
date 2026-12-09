/** ExplainPage — the explainability workbench.
 *
 *  Left: RiskTree decomposes the ring risk over the six parametric components
 *        with their fixed contract weights.
 *  Right: SHAP diverging bars for the selected account (hidden behind the
 *        privacy lens when viewed cross-bank).
 *  Below: ReasonsTree — GNNExplainer/SHAP-fused reasons branching into cited
 *        evidence — and the zero-hallucination grounded narrative. */
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import NarrativePanel from "../components/NarrativePanel";
import ShapBars from "../components/ShapBars";
import { ReasonsTree, RiskTree } from "../components/ExplainTree";
import { api, bankColor } from "../lib/api";

export default function ExplainPage() {
  const rings = useQuery({ queryKey: ["rings", "explain"], queryFn: () => api.rings({ limit: 50 }) });
  const [ringId, setRingId] = useState<string>("");
  const activeRingId = ringId || rings.data?.rings[0]?.ring_id || "";
  const detail = useQuery({
    queryKey: ["ring", activeRingId],
    queryFn: () => api.ring(activeRingId),
    enabled: !!activeRingId,
  });

  const members = detail.data?.members ?? [];
  const [token, setToken] = useState<string>("");
  const activeToken = token || members[0]?.token || "";
  const activeMember = useMemo(() => members.find((m) => m.token === activeToken), [members, activeToken]);

  const account = useQuery({
    queryKey: ["account", activeToken, activeMember?.bank_id],
    queryFn: () => api.account(activeToken, activeMember!.bank_id),
    enabled: !!activeToken && !!activeMember,
  });

  const ring = detail.data?.ring;

  return (
    <div data-testid="explain-page" className="flex flex-col gap-6">
      <div>
        <h1 className="font-news text-2xl glow-text">Explainability workbench</h1>
        <p className="newsreader text-sm mt-1">
          Every alert is decomposed into parametric risk components, SHAP feature attributions and
          citation-backed reasons. Numbers below are model outputs and ledger facts — never invented.
        </p>
      </div>

      {/* selectors */}
      <div className="data-surface tilt p-4 flex flex-wrap items-end gap-5">
        <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--ink-soft)" }}>
          ring
          <select
            value={activeRingId}
            onChange={(e) => {
              setRingId(e.target.value);
              setToken("");
            }}
            style={{ minWidth: 280, padding: "6px 8px" }}
          >
            {(rings.data?.rings ?? []).map((r) => (
              <option key={r.ring_id} value={r.ring_id}>
                {r.ring_id} · risk {r.ring_risk}/100 · {r.risk_band}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--ink-soft)" }}>
          account
          <select
            value={activeToken}
            onChange={(e) => setToken(e.target.value)}
            style={{ minWidth: 300, padding: "6px 8px" }}
            data-testid="account-select"
          >
            {members.map((m) => (
              <option key={m.token} value={m.token}>
                {m.token.slice(0, 18)}… · bank {m.bank_id} · {m.role}
              </option>
            ))}
          </select>
        </label>
        {ring && (
          <Link to={`/rings/${ring.ring_id}`} className="btn ml-auto">
            open full case workspace
          </Link>
        )}
      </div>

      {/* risk decomposition + SHAP */}
      <div className="grid gap-6" style={{ gridTemplateColumns: "minmax(0, 1.1fr) minmax(0, 1fr)" }}>
        <section className="data-surface tilt p-5">
          <h2 className="text-sm font-medium mb-1">How the ring risk score is composed</h2>
          <p className="text-xs mb-4" style={{ color: "var(--ink-soft)" }}>
            ring_risk = Σ weight × component × 100 — the exact contract formula.
          </p>
          {ring ? (
            <RiskTree components={ring.risk_components} ringRisk={ring.ring_risk} />
          ) : (
            <div className="skeleton" style={{ height: 260 }} />
          )}
        </section>

        <section className="data-surface tilt p-5">
          <h2 className="text-sm font-medium mb-1">Why this account was flagged</h2>
          <p className="text-xs mb-4" style={{ color: "var(--ink-soft)" }}>
            Diverging SHAP attributions from the local classifier head
            {activeMember ? (
              <>
                {" "}
                at <span className="mono-token">bank {activeMember.bank_id}</span>
              </>
            ) : null}
            .
          </p>
          {account.isLoading || detail.isLoading ? (
            <div className="skeleton" style={{ height: 260 }} />
          ) : account.data?.privacy_redacted || !account.data?.shap_attribution?.length ? (
            <div
              className="p-4 text-sm"
              style={{ background: "var(--surface-2)", border: "var(--hairline)", borderRadius: 3 }}
              data-testid="shap-withheld"
            >
              <b>Privacy lens active.</b>{" "}
              {account.data?.privacy_notice ??
                "SHAP detail for accounts held at other institutions is never exposed cross-bank — only a coarse federated risk score."}
            </div>
          ) : (
            <ShapBars rows={account.data!.shap_attribution!} />
          )}
          {account.data && (
            <div className="flex flex-wrap gap-2 mt-4">
              {(account.data.federation_badges ?? []).map((b) => (
                <span key={b} className="chip" style={{ fontSize: 10 }}>
                  {b}
                </span>
              ))}
              <span className="chip" style={{ fontSize: 10 }}>
                local risk {account.data.local_risk}
              </span>
              <span className="chip" style={{ fontSize: 10 }}>
                global score {account.data.global_score}
              </span>
              <span className="chip" style={{ fontSize: 10 }}>
                <span className="bank-dot" style={{ background: bankColor(account.data.bank_id) }} /> bank{" "}
                {account.data.bank_id}
              </span>
            </div>
          )}
        </section>
      </div>

      {/* reasons tree */}
      <section className="data-surface tilt p-5">
        <h2 className="text-sm font-medium mb-1">Reason taxonomy → cited evidence</h2>
        <p className="text-xs mb-4" style={{ color: "var(--ink-soft)" }}>
          GNNExplainer and SHAP signals fused into the nine-type reason taxonomy; every reason points
          at citation-addressable ledger facts.
        </p>
        {detail.data ? (
          <ReasonsTree reasons={detail.data.reasons} />
        ) : (
          <div className="skeleton" style={{ height: 180 }} />
        )}
      </section>

      {/* grounded narrative */}
      {detail.data && <NarrativePanel narrative={detail.data.narrative} reasons={detail.data.reasons} />}
    </div>
  );
}
