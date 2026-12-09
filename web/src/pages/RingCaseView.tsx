/** Ring case view — the case-board workspace:
 *  top strip (ring id/risk/banks/recommendation) → graph + money trail →
 *  why panel + narrative → decision bar. Ground-truth truth lines are
 *  evaluator-gated overlays. */
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import AccountDrawer from "../components/AccountDrawer";
import DecisionBar from "../components/DecisionBar";
import EvidencePanel from "../components/EvidencePanel";
import MoneyTrail from "../components/MoneyTrail";
import NarrativePanel from "../components/NarrativePanel";
import TransactionGraph from "../components/TransactionGraph";
import { BankBadge, RiskBar, ShapeThumbnail, Skeleton } from "../components/atoms";
import { api, formatDuration, formatINR, shortToken } from "../lib/api";
import { useConsoleStore } from "../store/useConsoleStore";

const BANK_NAMES: Record<string, string> = { A: "SBI", B: "HDFC", C: "ICICI", D: "PNB" };

export default function RingCaseView() {
  const { ringId = "" } = useParams();
  const {
    selectedNodeToken,
    setNode,
    openDrawer,
    lensBank,
    setLensBank,
    groundTruthVisible,
    toggleGroundTruth,
    highlightedReasonId,
  } = useConsoleStore();
  const [evaluatorToken] = useState("fraudmesh-evaluator-token");
  const [lensView, setLensView] = useState<"bank" | "federation">("bank");
  const [role] = useState<"analyst" | "lead" | "evaluator">("lead");

  const { data, isLoading, error } = useQuery({
    queryKey: ["ring", ringId],
    queryFn: () => api.ring(ringId),
    enabled: !!ringId,
  });

  const lensQuery = useQuery({
    queryKey: ["lens", ringId, lensBank, lensView],
    queryFn: () => api.lens(ringId, lensBank!, lensView, role),
    enabled: !!ringId && !!lensBank,
  });

  const groundTruth = useQuery({
    queryKey: ["ground-truth", ringId],
    queryFn: () => api.groundTruth(ringId, evaluatorToken),
    enabled: groundTruthVisible && !!ringId,
    retry: false,
  });

  const similar = useQuery({
    queryKey: ["similar", ringId],
    queryFn: () => api.similar(ringId),
    enabled: !!ringId,
  });

  const evidenceTokens = useMemo(() => {
    if (!data || !highlightedReasonId) return new Set<string>();
    const reason = data.reasons.find((r) => r.reason_id === highlightedReasonId);
    return new Set(reason?.evidence.map((e) => e.subject_token).filter(Boolean) as string[]);
  }, [data, highlightedReasonId]);

  if (isLoading) {
    return (
      <div className="grid gap-4">
        <Skeleton h={40} />
        <Skeleton h={520} />
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="data-surface p-6">
        <p style={{ color: "var(--alert)" }}>Could not load this ring: {(error as Error)?.message}</p>
        <Link to="/" className="underline">
          Back to ring queue
        </Link>
      </div>
    );
  }

  const { ring, members, edges, reasons, narrative, decision_history } = data;

  return (
    <div>
      {/* Top strip — one line of orientation */}
      <div className="data-surface tilt bracketed p-4 flex flex-wrap items-center gap-5">
        <div>
          <div className="text-xs text-ink-soft mono-token">{ring.ring_id}</div>
          <h1 className="font-news text-xl">
            Ring risk {ring.ring_risk}/100 · {ring.risk_band} · {ring.banks_spanned} banks
          </h1>
        </div>
        <ShapeThumbnail topology={ring.topology} size={96} />
        <div className="flex gap-1">
          {ring.bank_ids.map((b) => (
            <BankBadge key={b} bank={b} name={BANK_NAMES[b]} />
          ))}
        </div>
        <div className="tnum text-sm">
          {formatINR(ring.total_flow_paise)} total flow · {formatDuration(ring.duration_sec)} · {ring.member_count}{" "}
          accounts
        </div>
        <div className="ml-auto flex items-center gap-3">
          <span className="chip">model recommends: {ring.recommended_action.replaceAll("_", " ")}</span>
          <RiskBar score={ring.ring_risk} />
        </div>
      </div>

      <div className="newsreader mt-3 text-sm">{ring.summary}</div>

      {/* Ground-truth overlay (evaluator only) */}
      <div className="flex items-center gap-3 mt-2">
        <label className="flex items-center gap-2 text-xs">
          <input type="checkbox" checked={groundTruthVisible} onChange={toggleGroundTruth} data-testid="ground-truth-toggle" />
          Show ground truth (evaluator)
        </label>
        {groundTruthVisible && groundTruth.data && (
          <span className="chip" style={{ borderColor: "var(--caution)" }} data-testid="ground-truth-strip">
            truth: {groundTruth.data.topology} · {groundTruth.data.member_tokens.length} accounts · flow{" "}
            {formatINR(groundTruth.data.total_flow_paise)} · dwell {formatDuration(groundTruth.data.dwell_range_sec.min)}–
            {formatDuration(groundTruth.data.dwell_range_sec.max)}
          </span>
        )}
        {groundTruthVisible && groundTruth.isError && (
          <span className="chip text-xs" style={{ color: "var(--alert)" }}>
            ground truth requires the evaluator token
          </span>
        )}
      </div>

      {/* Zone 2 — graph + money trail */}
      <div className="grid gap-4 mt-4" style={{ gridTemplateColumns: lensBank ? "2fr 1fr" : "1fr" }}>
        <div className="flex flex-col gap-4">
          <TransactionGraph members={members} edges={edges} evidenceTokens={evidenceTokens} />
          <MoneyTrail members={members} edges={edges} width={lensBank ? 700 : 1100} />
        </div>

        {lensBank && lensQuery.data && (
          <div className="data-surface p-4" data-testid="lens-panel">
            <div className="flex items-center gap-2">
              <h3 className="text-sm font-medium">Bank lens · Bank {lensBank}</h3>
              <button className="btn ml-auto" style={{ padding: "2px 8px" }} onClick={() => setLensBank(null)}>
                Close lens
              </button>
            </div>
            <p className="text-xs text-ink-soft mt-2" data-testid="lens-banner">
              {lensQuery.data.banner}
            </p>
            <div className="grid grid-cols-2 gap-2 mt-3 text-xs tnum">
              <div className="data-surface p-2">
                Visible fragments<div className="text-lg">{lensQuery.data.fragmented_components_count}</div>
              </div>
              <div className="data-surface p-2">
                Hidden edges<div className="text-lg">{lensQuery.data.hidden_edge_count}</div>
              </div>
            </div>
            <ul className="mt-3 flex flex-col gap-1 text-xs">
              {lensQuery.data.nodes.map((n: any) => (
                <li key={n.stub_id ?? n.token} className="flex items-center gap-2">
                  <span className="bank-dot" style={{ background: `var(--bank-${n.bank_id})` }} />
                  <span className="mono-token">{n.stub_id ?? shortToken(n.token)}</span>
                  <span className="text-ink-soft">{n.stub_id ? "redacted external stub" : `local · ${n.role}`}</span>
                </li>
              ))}
            </ul>
            <p className="text-xs text-ink-soft mt-3">
              Fragmentation counterfactual: without Federation Lens, each bank sees only its own slice — external accounts
              become stubs and external-to-external edges disappear, splitting one ring into{" "}
              {lensQuery.data.fragmented_components_count} disconnected pieces.
            </p>
          </div>
        )}
      </div>

      {/* Member table — keyboard-accessible selection */}
      <div className="data-surface tilt mt-4" style={{ overflowX: "auto" }}>
        <table className="queue-table" data-testid="member-table">
          <thead>
            <tr>
              <th>Account</th>
              <th>Bank</th>
              <th>Role</th>
              <th>Local risk</th>
              <th>Global score</th>
              <th>Median dwell</th>
              <th>In / out degree</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr
                key={m.token}
                data-selected={selectedNodeToken === m.token}
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    setNode(m.token);
                  }
                }}
                onClick={() => setNode(m.token)}
                aria-label={`Select account ${shortToken(m.token)}`}
              >
                <td className="mono-token">{shortToken(m.token)}</td>
                <td>
                  <BankBadge bank={m.bank_id} />
                </td>
                <td>{m.role.replaceAll("_", " ")}</td>
                <td className="tnum">{m.local_risk.toFixed(2)}</td>
                <td className="tnum">{m.global_score.toFixed(2)}</td>
                <td className="tnum">{m.median_dwell_sec > 0 ? formatDuration(m.median_dwell_sec) : "—"}</td>
                <td className="tnum">
                  {m.in_degree} / {m.out_degree}
                </td>
                <td>
                  <button
                    className="btn"
                    style={{ padding: "2px 8px", fontSize: 11 }}
                    onClick={(e) => {
                      e.stopPropagation();
                      openDrawer(m.token);
                    }}
                  >
                    Open account
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Zone 3 — why + narrative */}
      <div className="grid gap-4 mt-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <EvidencePanel reasons={reasons} />
        <div className="flex flex-col gap-4">
          <NarrativePanel narrative={narrative} reasons={reasons} />
          <div className="data-surface p-4">
            <h3 className="text-sm font-medium mb-2">Bank lens entry points</h3>
            <p className="text-xs text-ink-soft mb-2">
              Open the bank-perspective lens to see exactly what Bank {lensBank ?? "A"} can observe, with external
              accounts redacted as stubs.
            </p>
            <div className="flex flex-wrap gap-2">
              {ring.bank_ids.map((b) => (
                <button key={b} className="btn" onClick={() => setLensBank(b)} data-testid={`lens-bank-${b}`}>
                  Open Bank {b} lens
                </button>
              ))}
              <button
                className="btn"
                onClick={() => {
                  setLensView(lensView === "bank" ? "federation" : "bank");
                  setLensBank(ring.bank_ids[0]);
                }}
              >
                {lensView === "bank" ? "Switch to federation view" : "Switch to bank view"}
              </button>
            </div>
          </div>
        </div>
      </div>

      {/* Similar closed cases */}
      {similar.data && (
        <div className="mt-4">
          <h3 className="text-sm font-medium mb-2">Similar closed cases</h3>
          <div className="grid gap-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
            {similar.data.results.map((r) => (
              <div key={r.case.case_id} className="data-surface p-4" data-testid="similar-case-card">
                <div className="flex items-center gap-2">
                  <span className="chip">{r.case.label.replaceAll("_", " ")}</span>
                  <span className="text-xs text-ink-soft tnum">similarity {r.similarity.toFixed(2)}</span>
                </div>
                <p className="newsreader text-sm mt-2">{r.case.shape_summary}</p>
                <p className="text-xs text-ink-soft mt-1">{r.match_reason}</p>
                <p className="text-xs mt-2">{r.case.reason_text}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Decision history */}
      {decision_history.length > 0 && (
        <div className="data-surface p-4 mt-4">
          <h3 className="text-sm font-medium mb-2">Decision history (append-only)</h3>
          <ul className="flex flex-col gap-2">
            {decision_history.map((d) => (
              <li key={d.decision_id} className="text-xs">
                <span className="chip">{d.action.replaceAll("_", " ")}</span>{" "}
                <span className="tnum text-ink-soft">{d.created_at}</span> · {d.actor_id} ({d.actor_role}) — {d.reason}
                {d.supersedes_decision_id && (
                  <span className="text-ink-soft"> · supersedes {d.supersedes_decision_id}</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Zone 4 — decision */}
      <div className="mt-4">
        <DecisionBar ring={ring} />
      </div>

      <AccountDrawer />
    </div>
  );
}
