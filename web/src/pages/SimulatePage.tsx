/** Simulate console — evaluator-only controls for labelled ring injection
 *  and poisoning stress, exercising the /api/sim/* endpoints end to end. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../lib/api";

export default function SimulatePage() {
  const [evaluatorToken, setEvaluatorToken] = useState("fraudmesh-evaluator-token");
  const [topology, setTopology] = useState<"chain" | "fan_out" | "gather_scatter" | "cycle">("chain");
  const [memberCount, setMemberCount] = useState(5);
  const [banksSpanned, setBanksSpanned] = useState(3);
  const [flow, setFlow] = useState(250_000_000);
  const [dwell, setDwell] = useState(300);
  const [ringRisk, setRingRisk] = useState(85);
  const [attack, setAttack] = useState<"signflip" | "label_flip" | "scaled_replacement">("signflip");
  const [bank, setBank] = useState("B");
  const [intensity, setIntensity] = useState(0.8);
  const [notice, setNotice] = useState<string | null>(null);
  const queryClient = useQueryClient();

  const inject = useMutation({
    mutationFn: () =>
      api.injectRing(
        {
          topology,
          member_count: memberCount,
          banks_spanned: banksSpanned,
          total_flow_paise: flow,
          dwell_sec: dwell,
          ring_risk_target: ringRisk,
        } as any,
        evaluatorToken,
      ),
    onSuccess: (r) => {
      setNotice(`Injected ${r.ring_id} — ${r.message}`);
      queryClient.invalidateQueries({ queryKey: ["rings"] });
    },
    onError: (e) => setNotice(`Injection refused: ${(e as Error).message}`),
  });

  const poison = useMutation({
    mutationFn: () => api.poison({ attack, compromised_bank: bank, intensity } as any, evaluatorToken),
    onSuccess: (r) => setNotice(r.message),
    onError: (e) => setNotice(`Poisoning refused: ${(e as Error).message}`),
  });

  return (
    <div>
      <h1 className="font-news text-2xl glow-text">Simulate</h1>
      <p className="text-sm text-ink-soft mb-4">
        Evaluator console. Both sections require role <code>evaluator</code> and a valid X-Evaluator-Token — the API
        rejects everything else with 403.
      </p>

      <div className="data-surface p-4 mb-4">
        <label className="text-xs text-ink-soft block mb-1" htmlFor="eval-token">
          Evaluator token
        </label>
        <input
          id="eval-token"
          className="mono-token p-2"
          style={{ border: "var(--hairline)", borderRadius: 2, minWidth: 320 }}
          value={evaluatorToken}
          onChange={(e) => setEvaluatorToken(e.target.value)}
        />
      </div>

      <div className="grid gap-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <div className="data-surface p-4">
          <h3 className="text-sm font-medium mb-2">Inject labelled ring</h3>
          <div className="flex flex-col gap-3 text-sm">
            <label className="flex items-center gap-2">
              Topology
              <select className="btn" value={topology} onChange={(e) => setTopology(e.target.value as any)}>
                <option value="chain">chain</option>
                <option value="fan_out">fan out</option>
                <option value="gather_scatter">gather scatter</option>
                <option value="cycle">cycle</option>
              </select>
            </label>
            <label className="flex items-center gap-2">
              Members
              <input
                type="range"
                min={3}
                max={8}
                value={memberCount}
                onChange={(e) => setMemberCount(Number(e.target.value))}
                aria-label="Member count"
              />
              <span className="tnum">{memberCount}</span>
            </label>
            <label className="flex items-center gap-2">
              Banks spanned
              <input
                type="range"
                min={2}
                max={4}
                value={banksSpanned}
                onChange={(e) => setBanksSpanned(Number(e.target.value))}
                aria-label="Banks spanned"
              />
              <span className="tnum">{banksSpanned}</span>
            </label>
            <label className="flex items-center gap-2">
              Total flow (paise)
              <input
                type="number"
                className="btn tnum"
                value={flow}
                onChange={(e) => setFlow(Number(e.target.value))}
                style={{ width: 160 }}
              />
            </label>
            <label className="flex items-center gap-2">
              Target ring risk
              <input
                type="range"
                min={30}
                max={99}
                value={ringRisk}
                onChange={(e) => setRingRisk(Number(e.target.value))}
                aria-label="Target ring risk"
              />
              <span className="tnum">{ringRisk}</span>
            </label>
            <button className="btn btn-primary" onClick={() => inject.mutate()} data-testid="inject-ring">
              {inject.isPending ? "Injecting…" : "Inject ring into live stream"}
            </button>
          </div>
        </div>

        <div className="data-surface p-4">
          <h3 className="text-sm font-medium mb-2">Poisoning stress</h3>
          <div className="flex flex-col gap-3 text-sm">
            <label className="flex items-center gap-2">
              Attack
              <select className="btn" value={attack} onChange={(e) => setAttack(e.target.value as any)}>
                <option value="signflip">sign flip</option>
                <option value="label_flip">label flip</option>
                <option value="scaled_replacement">scaled replacement</option>
              </select>
            </label>
            <label className="flex items-center gap-2">
              Compromised bank
              <select className="btn" value={bank} onChange={(e) => setBank(e.target.value)}>
                {["A", "B", "C", "D"].map((b) => (
                  <option key={b} value={b}>
                    Bank {b}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2">
              Intensity
              <input
                type="range"
                min={0.1}
                max={1}
                step={0.1}
                value={intensity}
                onChange={(e) => setIntensity(Number(e.target.value))}
                aria-label="Poisoning intensity"
              />
              <span className="tnum">{intensity.toFixed(1)}</span>
            </label>
            <button className="btn btn-alert" onClick={() => poison.mutate()} data-testid="run-poison">
              {poison.isPending ? "Running live comparison…" : "Run live FedAvg vs FedTrimmedAvg comparison"}
            </button>
            <p className="text-xs text-ink-soft">
              The comparison trains real in-process federated rounds on a graph sample — FedAvg absorbs poisoned
              updates while FedTrimmedAvg trims them.
            </p>
          </div>
        </div>
      </div>

      {notice && (
        <div className="data-surface p-3 mt-4 text-sm" data-testid="sim-notice">
          {notice}
        </div>
      )}
    </div>
  );
}
