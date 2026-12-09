import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import ShapBars from "../../components/ShapBars";
import { ReasonsTree, RiskTree, RISK_WEIGHTS } from "../../components/ExplainTree";
import type { Reason, RiskComponents } from "../../components/ExplainTree";

const rc: RiskComponents = {
  pass_through: 0.92,
  velocity: 0.85,
  cross_bank_spread: 1.0,
  amount_concentration: 0.7,
  device_correlation: 0.75,
  topology_match: 0.88,
};

const reasons: Reason[] = [
  {
    reason_id: "rsn_01",
    reason_type: "RAPID_PASS_THROUGH",
    weight: 0.31,
    headline: "Funds forwarded nearly intact",
    evidence: [
      { evidence_id: "ev_01", metric: "median_dwell_sec", value: 660, unit: "sec", source: "ledger" },
      { evidence_id: "ev_02", metric: "forwarding_ratio", value: 0.998, unit: "ratio", source: "gnn_explainer" },
    ],
  },
];

describe("explainability visualizations", () => {
  it("RiskTree decomposes the score with the contract weights", () => {
    render(<RiskTree components={rc} ringRisk={87} />);
    expect(screen.getByTestId("risk-tree")).toBeTruthy();
    // exact weighted contributions: 0.25*0.92*100 = 23.0 pts
    expect(screen.getByText(/23\.0 pts/)).toBeTruthy();
    // all six components present
    for (const w of RISK_WEIGHTS) {
      expect(screen.getByText(new RegExp(w.label, "i"))).toBeTruthy();
    }
  });

  it("ShapBars orders by |shap| and renders diverging directions", () => {
    render(
      <ShapBars
        rows={[
          { feature: "flow_through_ratio", value: 0.999, shap_value: 0.42 },
          { feature: "median_dwell_sec_norm", value: 0.12, shap_value: -0.05 },
        ]}
      />,
    );
    expect(screen.getByTestId("shap-bars")).toBeTruthy();
    expect(screen.getByText("+0.42")).toBeTruthy();
    expect(screen.getByText("-0.05")).toBeTruthy();
  });

  it("ReasonsTree renders reason nodes and cited evidence values", () => {
    render(<ReasonsTree reasons={reasons} />);
    expect(screen.getByTestId("reason-RAPID_PASS_THROUGH")).toBeTruthy();
    // 660 sec renders as 11 min
    expect(screen.getByText("11 min")).toBeTruthy();
    // ratio renders as percent
    expect(screen.getByText("99.8%")).toBeTruthy();
  });
});
