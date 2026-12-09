/** In-memory fixtures for MSW (standalone frontend verification + Vitest).
 *  Shapes follow the frozen contract exactly. */
import type {
  AccountProfile,
  CaseList,
  ClosedCase,
  Decision,
  EvaluationMetrics,
  HealthStatus,
  Ring,
  RingDetail,
  RingEdge,
  RingList,
  RingMember,
  SimilarCaseList,
} from "../lib/api";

export const T1 = "acc_8f2c9b41d7e03a5f6c1b2d3e4f5a6b7c";
export const T2 = "acc_1a2b3c4d5e6f70819203a4b5c6d7e8f9";
export const T3 = "acc_77aa88bb99cc00dd11ee22ff33aa44bb";
export const T4 = "acc_0f1e2d3c4b5a69788796a5b4c3d2e1f0";
export const T5 = "acc_c0ffee1234567890abcdef1234567890";
export const RING_A = "ring_9f2c41a0b7d3";
export const RING_B = "ring_5c0ffee12345";

export const ringA: Ring = {
  ring_id: RING_A,
  rank: 1,
  ring_risk: 87,
  risk_band: "critical",
  risk_components: {
    pass_through: 0.92,
    velocity: 0.85,
    cross_bank_spread: 1.0,
    amount_concentration: 0.7,
    device_correlation: 0.75,
    topology_match: 0.88,
  },
  banks_spanned: 3,
  bank_ids: ["A", "B", "C"],
  member_count: 5,
  edge_count: 5,
  total_flow_paise: 482500000,
  first_ts: "2026-12-08T18:12:44Z",
  last_ts: "2026-12-08T18:41:02Z",
  duration_sec: 1698,
  status: "open",
  summary:
    "Three-bank chain moved ₹48.25L through five accounts with median dwell 11 minutes and near-intact forwarding.",
  recommended_action: "freeze_account",
  is_cross_institution: true,
  topology: "chain",
  created_at: "2026-12-09T09:00:00Z",
  updated_at: "2026-12-09T09:00:00Z",
};

export const ringB: Ring = {
  ...ringA,
  ring_id: RING_B,
  rank: 2,
  ring_risk: 64,
  risk_band: "high",
  banks_spanned: 2,
  bank_ids: ["A", "B"],
  member_count: 3,
  edge_count: 2,
  total_flow_paise: 85000000,
  duration_sec: 7200,
  status: "open",
  summary: "Fan-out from one payer to two family accounts; long dwell, benign devices.",
  recommended_action: "dismiss_alert",
  topology: "fan_out",
};

export const members: RingMember[] = [
  {
    token: T1,
    bank_id: "A",
    role: "entry",
    local_risk: 0.83,
    global_score: 0.88,
    total_in_paise: 482500000,
    total_out_paise: 482000000,
    median_dwell_sec: 660,
    first_ts: "2026-12-08T18:12:44Z",
    last_ts: "2026-12-08T18:24:10Z",
    in_degree: 1,
    out_degree: 2,
    hashed_device_id: "dev_3fa9c2d17b8e4560",
  },
  {
    token: T2,
    bank_id: "B",
    role: "relay",
    local_risk: 0.79,
    global_score: 0.84,
    total_in_paise: 240000000,
    total_out_paise: 239500000,
    median_dwell_sec: 540,
    first_ts: "2026-12-08T18:24:10Z",
    last_ts: "2026-12-08T18:33:41Z",
    in_degree: 1,
    out_degree: 1,
    hashed_device_id: "dev_3fa9c2d17b8e4560",
  },
  {
    token: T3,
    bank_id: "C",
    role: "relay",
    local_risk: 0.71,
    global_score: 0.77,
    total_in_paise: 242500000,
    total_out_paise: 241800000,
    median_dwell_sec: 720,
    first_ts: "2026-12-08T18:25:02Z",
    last_ts: "2026-12-08T18:36:55Z",
    in_degree: 1,
    out_degree: 1,
    hashed_device_id: null,
  },
  {
    token: T4,
    bank_id: "B",
    role: "branch",
    local_risk: 0.66,
    global_score: 0.72,
    total_in_paise: 239500000,
    total_out_paise: 238900000,
    median_dwell_sec: 615,
    first_ts: "2026-12-08T18:33:41Z",
    last_ts: "2026-12-08T18:39:12Z",
    in_degree: 1,
    out_degree: 1,
    hashed_device_id: null,
  },
  {
    token: T5,
    bank_id: "A",
    role: "cash_out",
    local_risk: 0.86,
    global_score: 0.9,
    total_in_paise: 480700000,
    total_out_paise: 1200000,
    median_dwell_sec: 0,
    first_ts: "2026-12-08T18:36:55Z",
    last_ts: "2026-12-08T18:41:02Z",
    in_degree: 2,
    out_degree: 1,
    hashed_device_id: null,
  },
];

export const edges: RingEdge[] = [
  {
    edge_id: "edg_0a1b2c3d4e5f",
    tx_id: "tx_1122334455aa",
    token_u: T1,
    token_v: T2,
    bank_u: "A",
    bank_v: "B",
    amount_paise: 240000000,
    ts_epoch: 1765218250,
    ts_iso: "2026-12-08T18:24:10Z",
    channel: "P2P",
    is_cross_bank: true,
    is_suspicious: true,
    forwarding_ratio: 0.998,
    dwell_sec: 686,
  },
  {
    edge_id: "edg_1a2b3c4d5e6f",
    tx_id: "tx_2233445566bb",
    token_u: T1,
    token_v: T3,
    bank_u: "A",
    bank_v: "C",
    amount_paise: 242500000,
    ts_epoch: 1765218302,
    ts_iso: "2026-12-08T18:25:02Z",
    channel: "P2P",
    is_cross_bank: true,
    is_suspicious: true,
    forwarding_ratio: 0.997,
    dwell_sec: 738,
  },
  {
    edge_id: "edg_2a3b4c5d6e7f",
    tx_id: "tx_3344556677cc",
    token_u: T2,
    token_v: T4,
    bank_u: "B",
    bank_v: "B",
    amount_paise: 239500000,
    ts_epoch: 1765218821,
    ts_iso: "2026-12-08T18:33:41Z",
    channel: "TRANSFER",
    is_cross_bank: false,
    is_suspicious: true,
    forwarding_ratio: 0.998,
    dwell_sec: 571,
  },
  {
    edge_id: "edg_3a4b5c6d7e8f",
    tx_id: "tx_4455667788dd",
    token_u: T3,
    token_v: T5,
    bank_u: "C",
    bank_v: "A",
    amount_paise: 241800000,
    ts_epoch: 1765219015,
    ts_iso: "2026-12-08T18:36:55Z",
    channel: "P2P",
    is_cross_bank: true,
    is_suspicious: true,
    forwarding_ratio: 0.997,
    dwell_sec: 713,
  },
  {
    edge_id: "edg_4a5b6c7d8e9f",
    tx_id: "tx_5566778899ee",
    token_u: T4,
    token_v: T5,
    bank_u: "B",
    bank_v: "A",
    amount_paise: 238900000,
    ts_epoch: 1765219152,
    ts_iso: "2026-12-08T18:39:12Z",
    channel: "P2P",
    is_cross_bank: true,
    is_suspicious: true,
    forwarding_ratio: 0.998,
    dwell_sec: 331,
  },
];

export const ringDetailA: RingDetail = {
  ring: ringA,
  members,
  edges,
  transactions: edges.map((e) => ({
    tx_id: e.tx_id,
    token_u: e.token_u,
    token_v: e.token_v,
    bank_u: e.bank_u,
    bank_v: e.bank_v,
    amount_paise: e.amount_paise,
    amount_bucket: "b4_gt_10l",
    ts_epoch: e.ts_epoch,
    ts_iso: e.ts_iso,
    channel: e.channel,
    is_cross_bank: e.is_cross_bank,
    ring_id: RING_A,
  })),
  reasons: [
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
          subject_token: T1,
          bank_id: "A",
          source: "ring_discovery",
        },
        {
          evidence_id: "evd_forwarding_ratio",
          metric: "forwarding_ratio",
          value: 0.998,
          unit: "ratio",
          subject_token: T1,
          bank_id: "A",
          source: "ledger",
        },
      ],
    },
    {
      reason_id: "rsn_shared_device_9f2c",
      reason_type: "SHARED_DEVICE_CROSS_BANK",
      weight: 0.22,
      headline: "Same hashed device used across banks A and B",
      evidence: [
        {
          evidence_id: "evd_shared_device",
          metric: "shared_device_banks",
          value: 2,
          unit: "count",
          subject_token: T1,
          bank_id: null,
          source: "device_link",
        },
      ],
    },
    {
      reason_id: "rsn_ring_topology_match_9f2c",
      reason_type: "RING_TOPOLOGY_MATCH",
      weight: 0.18,
      headline: "Ring shape matches known mule topologies",
      evidence: [
        {
          evidence_id: "evd_topology_match_score",
          metric: "topology_match_score",
          value: 0.88,
          unit: "score",
          subject_token: null,
          bank_id: null,
          source: "ring_discovery",
        },
        {
          evidence_id: "evd_banks_spanned",
          metric: "banks_spanned",
          value: 3,
          unit: "count",
          subject_token: null,
          bank_id: null,
          source: "ring_discovery",
        },
      ],
    },
    {
      reason_id: "rsn_round_amount_9f2c",
      reason_type: "ROUND_AMOUNT",
      weight: 0.12,
      headline: "Round-amount transfers suggest negotiated pricing",
      evidence: [
        {
          evidence_id: "evd_round_amount_ratio",
          metric: "round_amount_ratio",
          value: 0.6,
          unit: "ratio",
          subject_token: T1,
          bank_id: "A",
          source: "ledger",
        },
      ],
    },
    {
      reason_id: "rsn_cash_out_terminal_9f2c",
      reason_type: "CASH_OUT_TERMINAL",
      weight: 0.1,
      headline: "Terminal cash-out closes the chain",
      evidence: [
        {
          evidence_id: "evd_cash_out_paise",
          metric: "cash_out_paise",
          value: 480700000,
          unit: "paise",
          subject_token: T5,
          bank_id: "A",
          source: "ledger",
        },
      ],
    },
  ],
  narrative: {
    provider: "template",
    validated: true,
    fallback_used: true,
    sentences: [
      {
        sentence:
          "A median dwell time of 11 minutes between inbound credits and onward transfers shows rapid pass-through behaviour.",
        cites: ["evd_median_dwell_sec"],
      },
      {
        sentence:
          "Each hop forwarded 99.8% of the received amount, leaving almost no economic residue at the intermediate accounts.",
        cites: ["evd_forwarding_ratio"],
      },
      {
        sentence: "Two ring accounts in different banks shared a device fingerprint, a strong cross-institution coordination signal.",
        cites: ["evd_shared_device"],
      },
      {
        sentence: "The ring matches known mule topologies with a topology-match score of 0.88 and spanning 3 banks.",
        cites: ["evd_topology_match_score", "evd_banks_spanned"],
      },
    ],
    attribution_label: "FraudMesh template narrator (offline)",
  },
  decision_history: [],
};

export const closedCases: ClosedCase[] = [
  {
    case_id: "case_a1b2c3d4e5f6",
    ring_id: "ring_5c0ffeeaaaaa",
    label: "confirmed_mule",
    outcome_action: "freeze_account",
    decided_by: "analyst_priya",
    decided_at: "2026-11-18T14:22:00Z",
    reason_text:
      "Four-bank scatter-gather cycle cashed out ₹61L within 42 minutes; device hash matched entry accounts in two banks. Confirmed mule chain.",
    ring_risk: 91,
    banks_spanned: 4,
    member_count: 6,
    total_flow_paise: 610000000,
    topology: "scatter_gather",
    shape_summary: "Scatter-gather: 2 entry accounts fan into 2 relays converging on 1 cash-out across 4 banks.",
    top_reason_types: ["FAN_IN_FAN_OUT", "SHARED_DEVICE_CROSS_BANK", "CASH_OUT_TERMINAL"],
    created_at: "2026-11-18T14:22:00Z",
  },
  {
    case_id: "case_b2c3d4e5f6a7",
    ring_id: "ring_77aa11bb22cc",
    label: "false_positive",
    outcome_action: "dismiss_alert",
    decided_by: "lead_arun",
    decided_at: "2026-11-20T09:05:00Z",
    reason_text:
      "Cluster was a family settlement ring during a wedding: round amounts but long dwell times, no cash-out terminal, and benign device patterns. Dismissed as false positive.",
    ring_risk: 66,
    banks_spanned: 2,
    member_count: 4,
    total_flow_paise: 85000000,
    topology: "fan_out",
    shape_summary: "Fan-out from one payer to three family accounts over two days; no onward layering.",
    top_reason_types: ["ROUND_AMOUNT", "FAN_IN_FAN_OUT"],
    created_at: "2026-11-20T09:05:00Z",
  },
  {
    case_id: "case_c3d4e5f6a7b8",
    ring_id: "ring_99dd33ee44ff",
    label: "escalated_pending",
    outcome_action: "escalate_to_team",
    decided_by: "analyst_meera",
    decided_at: "2026-12-02T16:40:00Z",
    reason_text:
      "Rapid pass-through chain across three banks with shared device, but one member is a known salary account awaiting confirmation from Bank D. Escalated to cross-bank task force.",
    ring_risk: 78,
    banks_spanned: 3,
    member_count: 5,
    total_flow_paise: 312000000,
    topology: "chain",
    shape_summary: "Chain of five hops, median dwell 9 minutes, terminal in branch channel.",
    top_reason_types: ["RAPID_PASS_THROUGH", "SHARED_DEVICE_CROSS_BANK"],
    created_at: "2026-12-02T16:40:00Z",
  },
];

export const metricsFixture: EvaluationMetrics = {
  generated_at: "2026-12-09T08:45:00Z",
  config: {
    num_banks: 4,
    num_accounts: 50000,
    num_transactions: 350000,
    planted_rings: 60,
    dirichlet_alpha: 0.5,
    fl_rounds: 12,
    local_epochs: 2,
    seeds: [13, 37, 73],
    epsilon_budgets: [1, 2, 4, 8, "inf"],
    model_family: "private_graphsage",
  },
  three_arm: {
    arms: [
      {
        arm: "A_isolated",
        aggregation: "none",
        privacy_mode: "no_dp",
        epsilon: "inf",
        ring_recall: {
          by_banks_spanned: {
            "1": { mean: 0.62, std: 0.05 },
            "2": { mean: 0.31, std: 0.06 },
            "3+": { mean: 0.12, std: 0.05 },
          },
          overall: { mean: 0.35, std: 0.04 },
        },
        ring_precision: { mean: 0.71, std: 0.05 },
        ring_f1: { mean: 0.47, std: 0.04 },
        member_purity: { mean: 0.58, std: 0.05 },
        median_time_to_detect_sec: { mean: 45200, std: 6100 },
        auroc: { mean: 0.812, std: 0.018 },
      },
      {
        arm: "B_fedavg",
        aggregation: "fedavg",
        privacy_mode: "no_dp",
        epsilon: "inf",
        ring_recall: {
          by_banks_spanned: {
            "1": { mean: 0.71, std: 0.04 },
            "2": { mean: 0.58, std: 0.05 },
            "3+": { mean: 0.41, std: 0.07 },
          },
          overall: { mean: 0.57, std: 0.04 },
        },
        ring_precision: { mean: 0.66, std: 0.06 },
        ring_f1: { mean: 0.61, std: 0.04 },
        member_purity: { mean: 0.62, std: 0.05 },
        median_time_to_detect_sec: { mean: 21400, std: 3400 },
        auroc: { mean: 0.867, std: 0.014 },
      },
      {
        arm: "C_fraudmesh_robust_dp",
        aggregation: "fed_trimmed_avg",
        privacy_mode: "two_tier_dp",
        epsilon: 4,
        ring_recall: {
          by_banks_spanned: {
            "1": { mean: 0.74, std: 0.03 },
            "2": { mean: 0.69, std: 0.04 },
            "3+": { mean: 0.63, std: 0.05 },
          },
          overall: { mean: 0.69, std: 0.03 },
        },
        ring_precision: { mean: 0.79, std: 0.04 },
        ring_f1: { mean: 0.73, std: 0.03 },
        member_purity: { mean: 0.81, std: 0.03 },
        median_time_to_detect_sec: { mean: 12800, std: 2100 },
        auroc: { mean: 0.901, std: 0.011 },
      },
    ],
  },
  poisoning: {
    compromised_bank: "B",
    attacks: [
      {
        attack: "signflip",
        curves: [
          {
            aggregation: "fedavg",
            by_round: [
              { round: 1, auroc: 0.86, attack_success_rate: 0.05 },
              { round: 4, auroc: 0.78, attack_success_rate: 0.22 },
              { round: 8, auroc: 0.66, attack_success_rate: 0.48 },
              { round: 12, auroc: 0.58, attack_success_rate: 0.61 },
            ],
          },
          {
            aggregation: "fed_trimmed_avg",
            by_round: [
              { round: 1, auroc: 0.87, attack_success_rate: 0.03 },
              { round: 4, auroc: 0.88, attack_success_rate: 0.02 },
              { round: 8, auroc: 0.89, attack_success_rate: 0.01 },
              { round: 12, auroc: 0.89, attack_success_rate: 0.01 },
            ],
          },
        ],
      },
    ],
  },
  privacy_tradeoff: [
    { epsilon: 1, delta: 0.00001, auroc: { mean: 0.842, std: 0.016 }, ring_recall_overall: { mean: 0.58, std: 0.04 }, head_grad_norm_clip: 1, encoder_clip_norm: 1.5 },
    { epsilon: 2, delta: 0.00001, auroc: { mean: 0.871, std: 0.013 }, ring_recall_overall: { mean: 0.63, std: 0.03 }, head_grad_norm_clip: 1, encoder_clip_norm: 1.5 },
    { epsilon: 4, delta: 0.00001, auroc: { mean: 0.901, std: 0.011 }, ring_recall_overall: { mean: 0.69, std: 0.03 }, head_grad_norm_clip: 1, encoder_clip_norm: 1.5 },
    { epsilon: 8, delta: 0.00001, auroc: { mean: 0.912, std: 0.01 }, ring_recall_overall: { mean: 0.71, std: 0.03 }, head_grad_norm_clip: 1, encoder_clip_norm: 1.5 },
    { epsilon: "inf", delta: 0.00001, auroc: { mean: 0.918, std: 0.009 }, ring_recall_overall: { mean: 0.72, std: 0.02 }, head_grad_norm_clip: 1, encoder_clip_norm: 1.5 },
  ],
  discovery_quality: {
    ring_precision: 0.79,
    ring_recall: 0.69,
    ring_f1: 0.73,
    member_purity: 0.81,
    median_time_to_detect_sec: 12800,
    louvain_ablation: { ring_precision: 0.52, ring_recall: 0.58, ring_f1: 0.55, member_purity: 0.54 },
  },
  per_bank_uplift: [
    { bank_id: "A", bank_name: "SBI", accounts: 14200, fraud_rate: 0.0062, isolated_auroc: { mean: 0.82, std: 0.02 }, federated_auroc: { mean: 0.9, std: 0.01 }, uplift: { mean: 0.08, std: 0.01 } },
    { bank_id: "B", bank_name: "HDFC", accounts: 13100, fraud_rate: 0.0088, isolated_auroc: { mean: 0.83, std: 0.02 }, federated_auroc: { mean: 0.91, std: 0.01 }, uplift: { mean: 0.08, std: 0.01 } },
    { bank_id: "C", bank_name: "ICICI", accounts: 12400, fraud_rate: 0.0029, isolated_auroc: { mean: 0.79, std: 0.02 }, federated_auroc: { mean: 0.89, std: 0.01 }, uplift: { mean: 0.1, std: 0.02 } },
    { bank_id: "D", bank_name: "PNB", accounts: 10300, fraud_rate: 0.0051, isolated_auroc: { mean: 0.8, std: 0.02 }, federated_auroc: { mean: 0.9, std: 0.01 }, uplift: { mean: 0.1, std: 0.02 } },
  ],
};

export function accountProfile(token: string, perspective = "A"): AccountProfile {
  const member = members.find((m) => m.token === token) ?? members[0];
  const redacted = perspective !== member.bank_id;
  return {
    token: member.token,
    bank_id: member.bank_id,
    perspective_bank: perspective,
    privacy_redacted: redacted,
    local_risk: member.local_risk,
    global_score: member.global_score,
    risk_band: member.global_score >= 0.8 ? "critical" : member.global_score >= 0.6 ? "high" : "medium",
    role: member.role,
    ring_ids: [RING_A],
    node_features: {
      in_degree_log: 0.42,
      out_degree_log: 0.55,
      total_in_paise_log: 0.85,
      total_out_paise_log: 0.85,
      flow_through_ratio: 0.999,
      median_dwell_sec_norm: 0.12,
      velocity_1h_peak: 0.91,
      velocity_24h_mean: 0.42,
      new_payee_ratio: 1,
      round_amount_ratio: 0.5,
      cross_bank_edge_ratio: 1,
      cash_out_terminal_flag: member.role === "cash_out" ? 1 : 0,
    },
    shap_attribution: redacted
      ? []
      : [
          { feature: "flow_through_ratio", value: 0.999, shap_value: 0.42 },
          { feature: "velocity_1h_peak", value: 0.91, shap_value: 0.31 },
          { feature: "cross_bank_edge_ratio", value: 1, shap_value: 0.22 },
          { feature: "new_payee_ratio", value: 1, shap_value: 0.14 },
          { feature: "round_amount_ratio", value: 0.5, shap_value: 0.08 },
          { feature: "median_dwell_sec_norm", value: 0.12, shap_value: -0.05 },
          { feature: "cash_out_terminal_flag", value: 0, shap_value: -0.02 },
        ],
    total_in_paise: member.total_in_paise,
    total_out_paise: member.total_out_paise,
    first_ts: member.first_ts,
    last_ts: member.last_ts,
    federation_badges: ["cross_bank_counterparties", "shared_device_cross_bank", "psi_linked", "high_velocity"],
    counterparties: redacted
      ? [
          {
            stub_id: "ext_31c0ffee9a2b",
            bank_id: "A",
            privacy_redacted: true,
            local_risk: 0.88,
          },
        ]
      : [T2, T3],
    privacy_notice: redacted
      ? `Privacy redaction: this account belongs to Bank ${member.bank_id}. Internal transactions and SHAP attribution are hidden from Bank ${perspective}.`
      : null,
  };
}

export function similarCases(): SimilarCaseList {
  return {
    ring_id: RING_A,
    results: [
      {
        case: closedCases[2],
        similarity: 0.87,
        match_reason: "Same chain topology with rapid pass-through and shared cross-bank device fingerprint.",
        shape_nodes: [
          { id: "n0", bank_id: "A", role: "entry" },
          { id: "n1", bank_id: "B", role: "relay" },
          { id: "n2", bank_id: "C", role: "relay" },
          { id: "n3", bank_id: "B", role: "branch" },
          { id: "n4", bank_id: "A", role: "cash_out" },
        ],
        shape_edges: [
          { source: "n0", target: "n1", is_cross_bank: true },
          { source: "n0", target: "n2", is_cross_bank: true },
          { source: "n1", target: "n3", is_cross_bank: false },
          { source: "n2", target: "n4", is_cross_bank: true },
          { source: "n3", target: "n4", is_cross_bank: true },
        ],
      },
      {
        case: closedCases[1],
        similarity: 0.62,
        match_reason: "Overlapping amount-splitting pattern but this one was dismissed as a false positive.",
        shape_nodes: [
          { id: "m0", bank_id: "A", role: "entry" },
          { id: "m1", bank_id: "A", role: "branch" },
          { id: "m2", bank_id: "B", role: "branch" },
        ],
        shape_edges: [
          { source: "m0", target: "m1", is_cross_bank: false },
          { source: "m0", target: "m2", is_cross_bank: true },
        ],
      },
    ],
  };
}

export function makeCaseList(labelCounts: CaseList["label_counts"] = { confirmed_mule: 120, false_positive: 80, escalated_pending: 20 }): CaseList {
  return { cases: closedCases, total: 220, limit: 50, offset: 0, label_counts: labelCounts };
}

export const healthFixture: HealthStatus = {
  status: "ok",
  version: "1.0.0",
  contract_version: "1.0.0",
  database: "sqlite",
  rings_loaded: 2,
  cases_indexed: 220,
  demo_read_only: false,
  generated_at: "2026-12-09T10:30:00Z",
};
