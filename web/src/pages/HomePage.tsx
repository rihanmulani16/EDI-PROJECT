/** Home — the FraudMesh landing page: hero with an animated 3D network graph,
 *  live platform stats, the seven project objectives, the federated pipeline,
 *  and a preview of the highest-risk rings from the live corpus. */
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import NetworkHero from "../components/NetworkHero";
import { api, formatINR } from "../lib/api";

const OBJECTIVES = [
  {
    title: "Privacy-preserving detection",
    body: "Mule signals are computed from ECDH-PSI account tokens and amount buckets. No raw PII, account numbers or names ever cross a bank boundary.",
    tag: "objective 1",
  },
  {
    title: "Cross-bank mule ring discovery",
    body: "Flow-pattern signatures and shared-device fingerprints link accounts across institutions into ranked ring candidates with parametric risk scoring.",
    tag: "objective 2",
  },
  {
    title: "Multi-bank digital twin",
    body: "A four-bank UPI twin (SBI, HDFC, ICICI, PNB) generates real multi-bank ledgers with Dirichlet-skewed fraud mix and planted mule rings.",
    tag: "objective 3",
  },
  {
    title: "Local GNN training",
    body: "Each bank trains PrivateGraphSAGE or PrivateGATv2 on its own ledger only. Raw transaction graphs stay inside the bank.",
    tag: "objective 4",
  },
  {
    title: "Federated learning",
    body: "Flower-style aggregation (FedAvg, Krum, Multi-Krum, FedTrimmedAvg) combines model updates — never data — and resists poisoned updates.",
    tag: "objective 5",
  },
  {
    title: "Differential privacy",
    body: "Two-Tier Opacus DP secures every model update: DP-SGD on the head, clipped encoder deltas with RDP accounting to a target ε.",
    tag: "objective 6",
  },
  {
    title: "Explainable AI",
    body: "GNNExplainer and SHAP attributions feed a nine-type reason taxonomy, a zero-hallucination narrative validator and the explainability workbench.",
    tag: "objective 7",
  },
];

const PIPELINE = [
  "UPI digital twin",
  "local private GNNs",
  "federated averaging + DP",
  "cross-bank ring discovery",
  "explainability (XAI)",
  "human decision",
];

export default function HomePage() {
  const health = useQuery({ queryKey: ["health"], queryFn: api.health });
  const rings = useQuery({ queryKey: ["rings", "home"], queryFn: () => api.rings({ limit: 5 }) });

  const stats = [
    { label: "rings detected", value: health.data?.rings_loaded ?? "—" },
    { label: "cases indexed (RAG)", value: health.data?.cases_indexed ?? "—" },
    { label: "banks linked", value: 4 },
    { label: "contract version", value: health.data?.contract_version ?? "1.0.0" },
  ];

  return (
    <div data-testid="home-page" className="flex flex-col gap-12">
      {/* ---------- hero ---------- */}
      <section className="grid gap-8 items-center" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.1fr)" }}>
        <div>
          <p className="mono-token text-xs mb-3" style={{ color: "var(--ink-soft)" }}>
            federated graph learning · UPI mule forensics · digital twin
          </p>
          <h1 className="font-news text-4xl leading-tight mb-4">
            Cross-bank mule rings, detected
            <br />
            <span style={{ color: "var(--neon)" }}>without sharing customer data</span>
          </h1>
          <p className="newsreader text-lg mb-6">
            FraudMesh links mule accounts across banks with privacy-preserving federation: each bank
            trains graph neural networks locally, model updates travel under differential privacy, and
            every alert arrives with cited, explainable evidence — ready for human decision.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link to="/rings" className="btn btn-primary">
              open ring queue
            </Link>
            <Link to="/explain" className="btn">
              explainability workbench
            </Link>
            <Link to="/trust" className="btn">
              trust and evaluation
            </Link>
          </div>
          <div className="flex flex-wrap gap-6 mt-8">
            {stats.map((s) => (
              <div key={s.label}>
                <div className="tnum text-2xl font-medium" style={{ color: "var(--neon)" }}>
                  {s.value}
                </div>
                <div className="text-xs" style={{ color: "var(--ink-soft)" }}>
                  {s.label}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="data-surface tilt bracketed" style={{ padding: 12, minHeight: 380 }}>
          <div className="flex items-center justify-between px-2 py-1">
            <span className="mono-token text-xs">live federation map</span>
            <span className="chip" style={{ fontSize: 10 }}>
              4 banks · 30 nodes · animated
            </span>
          </div>
          <div style={{ height: 340 }}>
            <NetworkHero />
          </div>
          <p className="text-xs px-2" style={{ color: "var(--ink-soft)" }}>
            Bank hubs in institutional colours; highlighted trace marks a cross-bank mule ring.
          </p>
        </div>
      </section>

      {/* ---------- objectives ---------- */}
      <section>
        <h2 className="font-news text-2xl mb-1">What FraudMesh delivers</h2>
        <p className="text-sm mb-5" style={{ color: "var(--ink-soft)" }}>
          Seven objectives, each implemented end-to-end and verified by the test suite.
        </p>
        <div className="grid gap-4" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))" }}>
          {OBJECTIVES.map((o) => (
            <article key={o.title} className="data-surface tilt p-5">
              <span className="chip" style={{ fontSize: 10 }}>
                {o.tag}
              </span>
              <h3 className="text-base font-medium mt-3 mb-2">{o.title}</h3>
              <p className="text-sm leading-relaxed" style={{ color: "var(--ink-soft)" }}>
                {o.body}
              </p>
            </article>
          ))}
        </div>
      </section>

      {/* ---------- pipeline ---------- */}
      <section>
        <h2 className="font-news text-2xl mb-1">How a signal becomes a decision</h2>
        <p className="text-sm mb-5" style={{ color: "var(--ink-soft)" }}>
          Data never leaves its bank; only gradients under DP and PSI tokens do.
        </p>
        <div className="data-surface tilt p-6">
          <div className="flex flex-wrap items-center gap-2">
            {PIPELINE.map((step, i) => (
              <div key={step} className="flex items-center gap-2">
                <div
                  className="chip"
                  style={{
                    padding: "8px 14px",
                    background: "var(--surface-2)",
                    borderColor: "var(--neon-dim)",
                    color: "var(--ink)",
                  }}
                >
                  {step}
                </div>
                {i < PIPELINE.length - 1 && (
                  <svg width="26" height="14" aria-hidden>
                    <path d="M0,7 L20,7 M14,2 L20,7 L14,12" fill="none" stroke="var(--neon)" strokeWidth="1.6" />
                  </svg>
                )}
              </div>
            ))}
          </div>
          <p className="newsreader text-sm mt-4">
            Federated averaging happens in the open with auditable aggregation rules — and every alert
            is backed by citation-addressable evidence before a human ever sees it.
          </p>
        </div>
      </section>

      {/* ---------- top rings preview ---------- */}
      <section>
        <div className="flex items-baseline justify-between mb-4">
          <h2 className="font-news text-2xl">Highest-risk rings right now</h2>
          <Link to="/rings" className="btn">
            view full queue
          </Link>
        </div>
        <div className="data-surface" style={{ overflowX: "auto" }}>
          <table className="queue-table">
            <thead>
              <tr>
                <th>ring</th>
                <th>risk</th>
                <th>summary</th>
                <th>flow</th>
                <th>banks</th>
              </tr>
            </thead>
            <tbody>
              {(rings.data?.rings ?? []).map((r) => (
                <tr key={r.ring_id}>
                  <td>
                    <Link to={`/rings/${r.ring_id}`} className="mono-token">
                      {r.ring_id}
                    </Link>
                  </td>
                  <td className="tnum" style={{ color: r.ring_risk >= 80 ? "var(--alert)" : "var(--ink)" }}>
                    {r.ring_risk}/100
                  </td>
                  <td style={{ maxWidth: 420 }}>
                    <span className="newsreader text-sm">{r.summary}</span>
                  </td>
                  <td className="tnum">{formatINR(r.total_flow_paise)}</td>
                  <td className="tnum">{r.banks_spanned}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <footer className="text-xs pb-6" style={{ color: "var(--ink-soft)" }}>
        FraudMesh v1.0.0 · contract v1.0.0 · no raw PII crosses a bank boundary · human-in-the-loop:
        the platform never auto-blocks.
      </footer>
    </div>
  );
}
