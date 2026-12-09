/** Decision bar — human-in-the-loop. Never auto-blocks; a reason of ≥10
 *  characters is mandatory before any decision can be recorded. */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { DecisionCreate, Ring } from "../lib/api";
import { api } from "../lib/api";

const ACTIONS: { value: DecisionCreate["action"]; label: string; cls: string; hint: string }[] = [
  { value: "freeze_account", label: "Freeze accounts", cls: "btn-alert", hint: "Freeze the ring's accounts at each bank" },
  { value: "escalate_to_team", label: "Escalate to team", cls: "btn", hint: "Send to the cross-bank task force" },
  { value: "dismiss_alert", label: "Dismiss alert", cls: "btn-safe", hint: "Mark as false positive and close" },
];

export default function DecisionBar({ ring, onRecorded }: { ring: Ring; onRecorded?: () => void }) {
  const [action, setAction] = useState<DecisionCreate["action"]>("freeze_account");
  const [reason, setReason] = useState("");
  const [actor] = useState(() => `analyst_${Math.random().toString(36).slice(2, 8)}`);
  const queryClient = useQueryClient();

  const mutation = useMutation({
    mutationFn: () =>
      api.decide(
        ring.ring_id,
        { action, reason, actor_id: actor, model_recommendation: ring.recommended_action },
        actor,
        "analyst",
      ),
    onSuccess: () => {
      setReason("");
      queryClient.invalidateQueries({ queryKey: ["ring", ring.ring_id] });
      queryClient.invalidateQueries({ queryKey: ["decisions"] });
      onRecorded?.();
    },
  });

  const valid = reason.trim().length >= 10;

  return (
    <div className="data-surface tilt bracketed p-4" data-testid="decision-bar">
      <h3 className="text-sm font-medium">Decision</h3>
      <p className="text-xs text-ink-soft mb-3">
        Model recommendation: <strong className="tnum">{ring.recommended_action.replaceAll("_", " ")}</strong>. The
        system never auto-blocks — a human decision is required and recorded immutably.
      </p>
      <div className="flex flex-wrap gap-2 mb-3" role="radiogroup" aria-label="Decision action">
        {ACTIONS.map((a) => (
          <button
            key={a.value}
            role="radio"
            aria-checked={action === a.value}
            className={`${a.cls} ${action === a.value ? "btn-primary" : ""}`}
            style={action === a.value && a.cls !== "btn" ? { background: "var(--ink)", color: "var(--surface)" } : undefined}
            onClick={() => setAction(a.value)}
            title={a.hint}
          >
            {a.label}
          </button>
        ))}
      </div>
      <label className="block text-xs text-ink-soft mb-1" htmlFor="decision-reason">
        Reason (required, at least 10 characters)
      </label>
      <textarea
        id="decision-reason"
        className="w-full p-2 text-sm"
        style={{ border: "var(--hairline)", borderRadius: 2, minHeight: 72, background: "var(--surface)" }}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        placeholder="Describe what in the money trail and evidence justifies this decision…"
        aria-describedby="decision-reason-help"
      />
      <div id="decision-reason-help" className="flex items-center gap-3 mt-2">
        <span className={`text-xs tnum ${valid ? "" : "text-ink-soft"}`} data-testid="reason-length">
          {reason.trim().length}/10 characters minimum
        </span>
        <button
          className="btn btn-primary ml-auto"
          disabled={!valid || mutation.isPending}
          onClick={() => mutation.mutate()}
          data-testid="record-decision"
        >
          {mutation.isPending ? "Recording…" : "Record decision"}
        </button>
      </div>
      {mutation.isError && (
        <p className="text-xs mt-2" style={{ color: "var(--alert)" }}>
          {(mutation.error as Error).message}
        </p>
      )}
      {mutation.isSuccess && (
        <p className="text-xs mt-2" style={{ color: "var(--safe)" }} data-testid="decision-recorded">
          Decision {mutation.data.decision_id} recorded immutably.
        </p>
      )}
    </div>
  );
}
