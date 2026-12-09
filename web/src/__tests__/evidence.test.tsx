/** Evidence panel — numbers must match cited evidence records exactly. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import EvidencePanel, { evidenceValue } from "../components/EvidencePanel";
import type { EvidenceItem, Reason } from "../lib/api";
import { useConsoleStore } from "../store/useConsoleStore";

const reasons: Reason[] = [
  {
    reason_id: "rsn_rapid_pass_through_9f2c",
    reason_type: "RAPID_PASS_THROUGH",
    weight: 0.31,
    headline: "Funds forwarded nearly intact within minutes",
    evidence: [
      {
        evidence_id: "evd_median_dwell_sec",
        metric: "median_dwell_sec",
        value: 660,
        unit: "sec",
        subject_token: "acc_8f2c9b41d7e03a5f6c1b2d3e4f5a6b7c",
        bank_id: "A",
        source: "ring_discovery",
      },
      {
        evidence_id: "evd_total_flow",
        metric: "total_flow_paise",
        value: 482500000,
        unit: "paise",
        subject_token: null,
        bank_id: null,
        source: "ledger",
      },
    ],
  },
];

describe("EvidencePanel", () => {
  it("renders each cited number as its display value", () => {
    render(<EvidencePanel reasons={reasons} />);
    const dwell = screen.getByTestId("evidence-median_dwell_sec");
    expect(within(dwell).getByTestId("evidence-value")).toHaveTextContent("11 min");
    const flow = screen.getByTestId("evidence-total_flow_paise");
    expect(within(flow).getByTestId("evidence-value")).toHaveTextContent("₹48.25L");
  });

  it("maps units to display formats exactly", () => {
    const cases: [EvidenceItem, string][] = [
      [{ evidence_id: "e", metric: "m", value: 482500000, unit: "paise", subject_token: null, bank_id: null, source: "ledger" }, "₹48.25L"],
      [{ evidence_id: "e", metric: "m", value: 660, unit: "sec", subject_token: null, bank_id: null, source: "ledger" }, "11 min"],
      [{ evidence_id: "e", metric: "m", value: 0.998, unit: "ratio", subject_token: null, bank_id: null, source: "ledger" }, "99.8%"],
      [{ evidence_id: "e", metric: "m", value: 3, unit: "count", subject_token: null, bank_id: null, source: "ledger" }, "3"],
    ];
    cases.forEach(([ev, expected]) => expect(evidenceValue(ev)).toBe(expected));
  });

  it('"Show on graph" focuses the cited token in the shared store', async () => {
    useConsoleStore.getState().reset();
    render(<EvidencePanel reasons={reasons} />);
    await userEvent.click(screen.getByRole("button", { name: /show median_dwell_sec on graph/i }));
    const s = useConsoleStore.getState();
    expect(s.graphFocusToken).toBe("acc_8f2c9b41d7e03a5f6c1b2d3e4f5a6b7c");
    expect(s.highlightedReasonId).toBe("rsn_rapid_pass_through_9f2c");
  });
});
