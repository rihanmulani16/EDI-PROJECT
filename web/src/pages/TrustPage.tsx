/** Trust and evaluation — real experiment metrics from /api/metrics. */
import { useQuery } from "@tanstack/react-query";
import {
  DiscoveryQualityChart,
  PerBankUpliftTable,
  PoisoningChart,
  PrivacyTradeoffChart,
  ThreeArmChart,
} from "../components/TrustCharts";
import { Skeleton } from "../components/atoms";
import { api } from "../lib/api";

export default function TrustPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["metrics"], queryFn: api.metrics });

  if (isLoading) {
    return (
      <div className="grid gap-4">
        <Skeleton h={40} />
        <Skeleton h={280} />
        <Skeleton h={280} />
      </div>
    );
  }
  if (error || !data) {
    return (
      <div className="data-surface p-6" style={{ color: "var(--alert)" }}>
        Evaluation metrics unavailable: {(error as Error)?.message}. Run <code>python -m ml.export_parquet</code> to
        regenerate data/processed/metrics.json.
      </div>
    );
  }

  return (
    <div>
      <h1 className="font-news text-2xl glow-text">Trust and evaluation</h1>
      <p className="text-sm text-ink-soft mb-1">
        Every number on this page comes from the exported experiment run (seeds{" "}
        {data.config.seeds.join(", ")}; generated {data.generated_at}).
      </p>
      <p className="text-xs text-ink-soft mb-4 tnum">
        {data.config.num_accounts.toLocaleString("en-IN")} accounts · {data.config.num_transactions.toLocaleString("en-IN")}{" "}
        transactions · {data.config.planted_rings} planted rings · Dirichlet α {data.config.dirichlet_alpha} ·{" "}
        {data.config.fl_rounds} FL rounds · model {data.config.model_family.replaceAll("_", " ")}
      </p>

      <div className="grid gap-4" style={{ gridTemplateColumns: "1fr 1fr" }}>
        <ThreeArmChart metrics={data} />
        <PrivacyTradeoffChart metrics={data} />
        <PoisoningChart metrics={data} />
        <DiscoveryQualityChart metrics={data} />
      </div>
      <div className="mt-4">
        <PerBankUpliftTable metrics={data} />
      </div>
    </div>
  );
}
