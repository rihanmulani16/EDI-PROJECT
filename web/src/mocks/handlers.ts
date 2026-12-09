/** MSW handlers mirroring the frozen FraudMesh API contract. */
import { http, HttpResponse } from "msw";
import type { Decision, Ring, RingMember } from "../lib/api";
import {
  RING_A,
  accountProfile,
  closedCases,
  edges,
  healthFixture,
  makeCaseList,
  members,
  metricsFixture,
  ringA,
  ringB,
  ringDetailA,
  similarCases,
} from "./fixtures";

interface MockState {
  rings: Ring[];
  decisions: Decision[];
  cases: typeof closedCases;
  poisoned: { attack: string; compromised_bank: string; intensity: number } | null;
  injectedCount: number;
}

export const mockState: MockState = {
  rings: [ringA, ringB],
  decisions: [],
  cases: [...closedCases],
  poisoned: null,
  injectedCount: 0,
};

export function resetMockState() {
  mockState.rings = [ringA, ringB];
  mockState.decisions = [];
  mockState.cases = [...closedCases];
  mockState.poisoned = null;
  mockState.injectedCount = 0;
}

const ok = (body: unknown) => HttpResponse.json(body as any);
const err = (status: number, code: string, message: string) =>
  HttpResponse.json({ error: { code, message } }, { status });

export const handlers = [
  http.get("*/api/health", () => ok(healthFixture)),

  http.get("*/api/rings", ({ request }) => {
    const url = new URL(request.url);
    let rings = [...mockState.rings];
    const bank = url.searchParams.get("bank");
    if (bank) rings = rings.filter((r) => r.bank_ids.includes(bank));
    const band = url.searchParams.get("risk_band");
    if (band) rings = rings.filter((r) => r.risk_band === band);
    const status = url.searchParams.get("status");
    if (status) rings = rings.filter((r) => r.status === status);
    const minPaise = url.searchParams.get("min_paise");
    if (minPaise) rings = rings.filter((r) => r.total_flow_paise >= Number(minPaise));
    if (url.searchParams.get("cross_bank_only") === "true") rings = rings.filter((r) => r.is_cross_institution);
    rings.sort((a, b) => (b.is_cross_institution ? 1 : 0) - (a.is_cross_institution ? 1 : 0) || b.ring_risk - a.ring_risk);
    return ok({ rings, total: rings.length, limit: 50, offset: 0 });
  }),

  http.get("*/api/rings/:ringId", ({ params }) => {
    const ring = mockState.rings.find((r) => r.ring_id === params.ringId);
    if (!ring) return err(404, "not_found", `ring not found: ${params.ringId}`);
    const decisions = mockState.decisions.filter((d) => d.ring_id === ring.ring_id);
    return ok({ ...ringDetailA, ring, decision_history: decisions });
  }),

  http.get("*/api/rings/:ringId/lens", ({ params, request }) => {
    const url = new URL(request.url);
    const bank = url.searchParams.get("bank") ?? "A";
    const view = url.searchParams.get("view") ?? "bank";
    const role = request.headers.get("X-FraudMesh-Role") ?? "analyst";
    const ring = mockState.rings.find((r) => r.ring_id === params.ringId);
    if (!ring) return err(404, "not_found", `ring not found: ${params.ringId}`);
    if (view === "federation" && role !== "lead" && role !== "evaluator") {
      return err(403, "forbidden", "federation lens view requires role lead or evaluator");
    }
    if (view === "federation") {
      return ok({
        ring_id: ring.ring_id,
        perspective_bank: bank,
        view: "federation",
        nodes: members,
        edges,
        fragmented_components_count: 1,
        privacy_redacted: false,
        banner: "Federation view: full cross-institution ring visible to lead/evaluator roles.",
        hidden_edge_count: 0,
      });
    }
    const local = members.filter((m) => m.bank_id === bank);
    const external = members.filter((m) => m.bank_id !== bank);
    const stub = (m: RingMember, i: number) => ({
      stub_id: `ext_${(m.token.replace("acc_", "") + "000000000000").slice(0, 12)}`,
      bank_id: m.bank_id,
      privacy_redacted: true as const,
      local_risk: m.local_risk,
    });
    const stubByToken = new Map(external.map((m, i) => [m.token, stub(m, i)]));
    const localTokens = new Set(local.map((m) => m.token));
    const visibleEdges: any[] = [];
    let hidden = 0;
    for (const e of edges) {
      const uL = localTokens.has(e.token_u);
      const vL = localTokens.has(e.token_v);
      if (!uL && !vL) {
        hidden += 1;
        continue;
      }
      visibleEdges.push({
        ...e,
        token_u: uL ? e.token_u : stubByToken.get(e.token_u)!.stub_id,
        token_v: vL ? e.token_v : stubByToken.get(e.token_v)!.stub_id,
      });
    }
    return ok({
      ring_id: ring.ring_id,
      perspective_bank: bank,
      view: "bank",
      nodes: [...local, ...external.map((m, i) => stub(m, i))],
      edges: visibleEdges,
      fragmented_components_count: 2,
      privacy_redacted: true,
      banner: `Bank lens: ${external.length} of ${members.length} ring accounts are held at other institutions and appear as redacted stubs. External-to-external edges are hidden, splitting the ring into 2 visible fragments.`,
      hidden_edge_count: hidden,
    });
  }),

  http.get("*/api/accounts/:token", ({ params, request }) => {
    const url = new URL(request.url);
    const perspective = url.searchParams.get("perspective_bank") ?? undefined;
    return ok(accountProfile(String(params.token), perspective));
  }),

  http.get("*/api/rings/:ringId/similar", () => ok(similarCases())),

  http.post("*/api/rings/:ringId/decision", async ({ params, request }) => {
    const body = (await request.json()) as { action: string; reason: string; actor_id: string; model_recommendation?: string };
    if (!body.reason || body.reason.length < 10) {
      return err(400, "validation_error", "reason must be at least 10 characters");
    }
    const ring = mockState.rings.find((r) => r.ring_id === params.ringId);
    if (!ring) return err(404, "not_found", `ring not found: ${params.ringId}`);
    const prev = mockState.decisions.filter((d) => d.ring_id === ring.ring_id);
    const decision: Decision = {
      decision_id: `dec_${(Math.random().toString(16) + "000000000000").slice(2, 14)}`,
      ring_id: ring.ring_id,
      action: body.action as Decision["action"],
      reason: body.reason,
      actor_id: body.actor_id,
      actor_role: (request.headers.get("X-FraudMesh-Role") as Decision["actor_role"]) ?? "analyst",
      model_recommendation: (body.model_recommendation as Decision["model_recommendation"]) ?? ring.recommended_action,
      supersedes_decision_id: prev.length ? prev[prev.length - 1].decision_id : null,
      created_at: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
      immutable: true,
    };
    mockState.decisions.push(decision);
    ring.status = decision.action === "freeze_account" ? "confirmed_mule" : decision.action === "escalate_to_team" ? "escalated_pending" : "false_positive";
    return HttpResponse.json(decision, { status: 201 });
  }),

  http.get("*/api/decisions", ({ request }) => {
    const url = new URL(request.url);
    const ringId = url.searchParams.get("ring_id");
    const decisions = ringId ? mockState.decisions.filter((d) => d.ring_id === ringId) : mockState.decisions;
    return ok({ decisions, total: decisions.length });
  }),

  http.get("*/api/cases", ({ request }) => {
    const url = new URL(request.url);
    let cases = [...mockState.cases];
    const label = url.searchParams.get("label");
    if (label) cases = cases.filter((c) => c.label === label);
    const q = url.searchParams.get("q");
    if (q) {
      const needle = q.toLowerCase();
      cases = cases.filter((c) => c.reason_text.toLowerCase().includes(needle) || c.shape_summary.toLowerCase().includes(needle));
    }
    return ok({
      cases,
      total: cases.length,
      limit: 50,
      offset: 0,
      label_counts: { confirmed_mule: 120, false_positive: 80, escalated_pending: 20 },
    });
  }),

  http.get("*/api/metrics", () => ok(metricsFixture)),

  http.get("*/api/stream/rings", () => {
    const encoder = new TextEncoder();
    const stream = new ReadableStream({
      start(controller) {
        const frame = (type: string, message: string) =>
          encoder.encode(`event: ${type}\ndata: ${JSON.stringify({ type, ts_iso: new Date().toISOString().replace(/\.\d+Z$/, "Z"), ring_id: null, message })}\n\n`);
        controller.enqueue(frame("keepalive", "connected to FraudMesh ring stream"));
        setTimeout(() => controller.close(), 50);
      },
    });
    return new HttpResponse(stream, {
      headers: {
        "Content-Type": "text/event-stream",
        "X-Accel-Buffering": "no",
        "Cache-Control": "no-cache, no-transform",
        Connection: "keep-alive",
      },
    });
  }),

  http.post("*/api/sim/inject-ring", async ({ request }) => {
    const role = request.headers.get("X-FraudMesh-Role");
    const token = request.headers.get("X-Evaluator-Token");
    if (role !== "evaluator" || token !== "fraudmesh-evaluator-token") {
      return err(403, "forbidden", "evaluator role and valid X-Evaluator-Token required");
    }
    const body = (await request.json()) as { topology: string; member_count: number; banks_spanned: number; total_flow_paise: number; ring_risk_target?: number };
    mockState.injectedCount += 1;
    const ringId = `ring_${(Math.random().toString(16) + "000000000000").slice(2, 14)}`;
    const injected: Ring = {
      ...ringA,
      ring_id: ringId,
      rank: 1,
      ring_risk: body.ring_risk_target ?? 82,
      risk_band: (body.ring_risk_target ?? 82) >= 80 ? "critical" : "high",
      banks_spanned: body.banks_spanned,
      member_count: body.member_count,
      total_flow_paise: body.total_flow_paise,
      topology: body.topology as Ring["topology"],
      summary: `Live-injected ${body.topology} ring: ${body.member_count} accounts across ${body.banks_spanned} banks.`,
    };
    mockState.rings.unshift(injected);
    return HttpResponse.json(
      { accepted: true, ring_id: ringId, message: `Injected labelled ${body.topology} ring with ${body.member_count} members across ${body.banks_spanned} banks.` },
      { status: 202 },
    );
  }),

  http.post("*/api/sim/poison", async ({ request }) => {
    const role = request.headers.get("X-FraudMesh-Role");
    const token = request.headers.get("X-Evaluator-Token");
    if (role !== "evaluator" || token !== "fraudmesh-evaluator-token") {
      return err(403, "forbidden", "evaluator role and valid X-Evaluator-Token required");
    }
    const body = (await request.json()) as { attack: string; compromised_bank: string; intensity: number };
    mockState.poisoned = body;
    const degrade = body.intensity * 0.35;
    return ok({
      accepted: true,
      attack: body.attack,
      compromised_bank: body.compromised_bank,
      intensity: body.intensity,
      fedavg_auroc_estimate: Number((0.9 - degrade).toFixed(4)),
      trimmed_mean_auroc_estimate: 0.885,
      message: `${body.attack} poisoning armed on Bank ${body.compromised_bank} at intensity ${body.intensity}. FedAvg degrades while FedTrimmedAvg holds.`,
    });
  }),

  http.get("*/api/sim/ground-truth/:ringId", ({ params, request }) => {
    const role = request.headers.get("X-FraudMesh-Role");
    const token = request.headers.get("X-Evaluator-Token");
    if (role !== "evaluator" || token !== "fraudmesh-evaluator-token") {
      return err(403, "forbidden", "evaluator role and valid X-Evaluator-Token required");
    }
    return ok({
      ring_id: params.ringId,
      source: "planted_synthetic",
      topology: "chain",
      member_tokens: members.map((m) => m.token),
      banks_spanned: 3,
      total_flow_paise: 482500000,
      first_ts: "2026-12-08T18:12:44Z",
      last_ts: "2026-12-08T18:41:02Z",
      dwell_range_sec: { min: 331, max: 738 },
      forwarding_ratio_range: { min: 0.997, max: 0.998 },
      label: "mule_ring",
    });
  }),
];
