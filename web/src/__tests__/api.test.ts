/** MSW-backed API client tests — mirrors the frozen contract exactly. */
import { describe, expect, it } from "vitest";
import { api, ApiError, formatINR, shortToken } from "../lib/api";
import { mockState } from "../mocks/handlers";
import { RING_A, T1, ringDetailA } from "../mocks/fixtures";

describe("api client", () => {
  it("lists rings with filters", async () => {
    const all = await api.rings();
    expect(all.total).toBe(2);
    const critical = await api.rings({ risk_band: "critical" });
    expect(critical.rings.map((r) => r.ring_id)).toEqual([RING_A]);
    const bankC = await api.rings({ bank: "C" });
    expect(bankC.total).toBe(1);
  });

  it("fetches ring detail with reasons and narrative", async () => {
    const detail = await api.ring(RING_A);
    expect(detail.ring.ring_risk).toBe(87);
    expect(detail.reasons.length).toBe(5);
    expect(detail.narrative.sentences.length).toBeGreaterThan(0);
    detail.narrative.sentences.forEach((s) => expect(s.cites.length).toBeGreaterThan(0));
  });

  it("404s on unknown rings with structured error code", async () => {
    await expect(api.ring("ring_missing")).rejects.toMatchObject({ code: "not_found", status: 404 });
  });

  it("redacts the bank lens", async () => {
    const lens = await api.lens(RING_A, "B", "bank");
    expect(lens.privacy_redacted).toBe(true);
    expect(lens.hidden_edge_count).toBeGreaterThanOrEqual(1);
    const tokens = lens.nodes.filter((n: any) => n.token).map((n: any) => n.token);
    expect(tokens).not.toContain(T1);
  });

  it("gates the federation lens behind role lead/evaluator", async () => {
    await expect(api.lens(RING_A, "A", "federation", "analyst")).rejects.toMatchObject({ code: "forbidden" });
    const ok = await api.lens(RING_A, "A", "federation", "lead");
    expect(ok.privacy_redacted).toBe(false);
  });

  it("rejects short decision reasons server-side", async () => {
    await expect(
      api.decide(RING_A, { action: "dismiss_alert", reason: "short", actor_id: "t", model_recommendation: "dismiss_alert" }, "t"),
    ).rejects.toMatchObject({ code: "validation_error" });
  });

  it("chains superseding decisions in append-only order", async () => {
    const d1 = await api.decide(
      RING_A,
      { action: "freeze_account", reason: "Strong pass-through evidence across three banks.", actor_id: "analyst_1", model_recommendation: "freeze_account" },
      "analyst_1",
    );
    expect(d1.immutable).toBe(true);
    const d2 = await api.decide(
      RING_A,
      { action: "dismiss_alert", reason: "On review this was a family settlement.", actor_id: "lead_1", model_recommendation: "freeze_account" },
      "lead_1",
      "lead",
    );
    expect(d2.supersedes_decision_id).toBe(d1.decision_id);
    const list = await api.decisions(RING_A);
    expect(list.total).toBe(2);
    expect(mockState.decisions).toHaveLength(2);
  });

  it("requires the evaluator token for sim endpoints", async () => {
    await expect(
      api.injectRing({ topology: "chain", member_count: 4, banks_spanned: 2, total_flow_paise: 1000 } as any, "wrong"),
    ).rejects.toMatchObject({ code: "forbidden" });
    const res = await api.injectRing(
      { topology: "chain", member_count: 4, banks_spanned: 2, total_flow_paise: 1000, ring_risk_target: 80 } as any,
      "fraudmesh-evaluator-token",
    );
    expect(res.accepted).toBe(true);
  });

  it("formats money as INR lakh/crore with tabular semantics", () => {
    expect(formatINR(482500000)).toBe("₹48.25L");
    expect(formatINR(2500000000)).toBe("₹2.50Cr");
    expect(formatINR(99900)).toBe("₹999");
    expect(shortToken(T1)).toBe("acc_8f2c…6b7c");
  });

  it("keeps reason evidence ids stable for citation anchors", () => {
    const ids = ringDetailA.reasons.flatMap((r) => r.evidence.map((e) => e.evidence_id));
    expect(ids).toContain("evd_median_dwell_sec");
    expect(new Set(ids).size).toBe(ids.length);
  });
});
