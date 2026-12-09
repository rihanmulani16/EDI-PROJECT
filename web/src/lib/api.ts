/** Typed API client over the generated OpenAPI types. */
import type { components } from "../types/api.generated";

export type Ring = components["schemas"]["Ring"];
export type RingList = components["schemas"]["RingList"];
export type RingDetail = components["schemas"]["RingDetail"];
export type RingLens = components["schemas"]["RingLens"];
export type RingMember = components["schemas"]["RingMember"];
export type RingEdge = components["schemas"]["RingEdge"];
export type LensEdge = components["schemas"]["LensEdge"];
export type ExternalCounterpartyStub = components["schemas"]["ExternalCounterpartyStub"];
export type AccountProfile = components["schemas"]["AccountProfile"];
export type Decision = components["schemas"]["Decision"];
export type DecisionCreate = components["schemas"]["DecisionCreate"];
export type DecisionList = components["schemas"]["DecisionList"];
export type ClosedCase = components["schemas"]["ClosedCase"];
export type CaseList = components["schemas"]["CaseList"];
export type SimilarCaseList = components["schemas"]["SimilarCaseList"];
export type EvaluationMetrics = components["schemas"]["EvaluationMetrics"];
export type Narrative = components["schemas"]["Narrative"];
export type Reason = components["schemas"]["Reason"];
export type EvidenceItem = components["schemas"]["EvidenceItem"];
export type HealthStatus = components["schemas"]["HealthStatus"];
export type StreamEvent = components["schemas"]["StreamEvent"];
export type GroundTruthRing = components["schemas"]["GroundTruthRing"];
export type InjectRingRequest = components["schemas"]["InjectRingRequest"];
export type InjectRingResponse = components["schemas"]["InjectRingResponse"];
export type PoisonRequest = components["schemas"]["PoisonRequest"];
export type PoisonResponse = components["schemas"]["PoisonResponse"];
export type Transaction = components["schemas"]["Transaction"];
export type RiskComponents = components["schemas"]["RiskComponents"];

const BASE = (import.meta as any).env?.VITE_API_URL ?? "";

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit & { role?: string; actor?: string; evaluatorToken?: string }): Promise<T> {
  const headers: Record<string, string> = { ...(init?.headers as Record<string, string>) };
  if (init?.body) headers["Content-Type"] = "application/json";
  if (init?.role) headers["X-FraudMesh-Role"] = init.role;
  if (init?.actor) headers["X-FraudMesh-Actor"] = init.actor;
  if (init?.evaluatorToken) headers["X-Evaluator-Token"] = init.evaluatorToken;
  const res = await fetch(`${BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    let code = "internal_error";
    let message = res.statusText;
    try {
      const body = await res.json();
      code = body?.error?.code ?? code;
      message = body?.error?.message ?? message;
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, code, message);
  }
  return (await res.json()) as T;
}

export interface RingFilters {
  bank?: string;
  risk_band?: string;
  status?: string;
  min_paise?: number;
  cross_bank_only?: boolean;
  limit?: number;
  offset?: number;
  sort?: string;
}

function qs(params: Record<string, unknown>): string {
  const usp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") usp.set(k, String(v));
  });
  const s = usp.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request<HealthStatus>("/api/health"),
  rings: (f: RingFilters = {}) => request<RingList>(`/api/rings${qs(f as Record<string, unknown>)}`),
  ring: (ringId: string) => request<RingDetail>(`/api/rings/${ringId}`),
  lens: (ringId: string, bank: string, view: "bank" | "federation" = "bank", role?: string) =>
    request<RingLens>(`/api/rings/${ringId}/lens${qs({ bank, view })}`, { role }),
  account: (token: string, perspectiveBank?: string) =>
    request<AccountProfile>(`/api/accounts/${token}${qs({ perspective_bank: perspectiveBank })}`),
  similar: (ringId: string, topK = 3) => request<SimilarCaseList>(`/api/rings/${ringId}/similar${qs({ top_k: topK })}`),
  decide: (ringId: string, body: DecisionCreate, actor: string, role = "analyst") =>
    request<Decision>(`/api/rings/${ringId}/decision`, { method: "POST", body: JSON.stringify(body), actor, role }),
  decisions: (ringId?: string) => request<DecisionList>(`/api/decisions${qs({ ring_id: ringId })}`),
  cases: (params: { label?: string; q?: string; limit?: number; offset?: number } = {}) =>
    request<CaseList>(`/api/cases${qs(params)}`),
  metrics: () => request<EvaluationMetrics>("/api/metrics"),
  injectRing: (body: InjectRingRequest, evaluatorToken: string) =>
    request<InjectRingResponse>("/api/sim/inject-ring", {
      method: "POST",
      body: JSON.stringify(body),
      role: "evaluator",
      evaluatorToken,
    }),
  poison: (body: PoisonRequest, evaluatorToken: string) =>
    request<PoisonResponse>("/api/sim/poison", {
      method: "POST",
      body: JSON.stringify(body),
      role: "evaluator",
      evaluatorToken,
    }),
  groundTruth: (ringId: string, evaluatorToken: string) =>
    request<GroundTruthRing>(`/api/sim/ground-truth/${ringId}`, { role: "evaluator", evaluatorToken }),
};

/** SSE subscription with auto-reconnect; returns an unsubscribe fn. */
export function subscribeRings(onEvent: (ev: StreamEvent) => void, onError?: (e: Event) => void): () => void {
  const source = new EventSource(`${BASE}/api/stream/rings`);
  const handler = (e: MessageEvent) => {
    try {
      onEvent(JSON.parse(e.data) as StreamEvent);
    } catch {
      /* ignore malformed frames */
    }
  };
  ["ring_created", "ring_updated", "decision_recorded", "poison_update", "keepalive"].forEach((t) =>
    source.addEventListener(t, handler as EventListener),
  );
  source.onerror = (e) => onError?.(e);
  return () => source.close();
}

export function formatINR(paise: number): string {
  const inr = paise / 100;
  if (inr >= 10_000_000) return `₹${(inr / 10_000_000).toFixed(2)}Cr`;
  if (inr >= 100_000) return `₹${(inr / 100_000).toFixed(2)}L`;
  return `₹${inr.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export function shortToken(token: string): string {
  return token.length > 12 ? `${token.slice(0, 8)}…${token.slice(-4)}` : token;
}

export function formatDuration(sec: number): string {
  if (sec < 60) return `${sec}s`;
  if (sec < 3600) return `${Math.round(sec / 60)} min`;
  if (sec < 86400) return `${(sec / 3600).toFixed(1)} h`;
  return `${(sec / 86400).toFixed(1)} d`;
}

export function bankColor(bank: string): string {
  return `var(--bank-${bank})`;
}
