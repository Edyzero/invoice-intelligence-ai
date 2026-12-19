import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type { EvaluationReport, ProviderEvaluationMetrics } from "../types/api";

function pct(val: number | undefined | null): string {
  if (val === undefined || val === null) return "—";
  return `${(val * 100).toFixed(1)}%`;
}

export function EvaluationPage() {
  const [report, setReport] = useState<EvaluationReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getEvaluation()
      .then(setReport)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load evaluation report."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="h-64 animate-pulse rounded-lg border border-slate-200 bg-white" />;
  }

  if (error) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error}
      </div>
    );
  }

  if (!report || !report.available || !report.providers) {
    return (
      <div className="mx-auto max-w-3xl rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
        <h1 className="text-xl font-semibold text-slate-900">Evaluation Metrics Not Yet Generated</h1>
        <p className="mt-2 text-sm text-slate-600">
          {report?.message ||
            "Run the reproducible evaluation harness to generate real measured metrics on the frozen evaluation split. No fabricated numbers are displayed."}
        </p>
        <code className="mt-4 inline-block rounded bg-slate-900 px-3 py-1.5 font-mono text-xs text-slate-100">
          python scripts/run_evaluation.py
        </code>
      </div>
    );
  }

  const providerList: ProviderEvaluationMetrics[] = Object.values(report.providers);
  const testedProviders = providerList.filter((p) => p.status === "TESTED");

  // Build slice comparison chart data across all tested providers
  const sliceNames = ["clean_pdf", "scanned_invoice", "degraded_image", "unseen_layout", "unseen_vendor"];
  const sliceChartData = sliceNames.map((slice) => {
    const row: Record<string, any> = { slice: slice.replace(/_/g, " ") };
    for (const p of testedProviders) {
      const s = p.slices?.[slice];
      row[p.provider] = s ? Number((s.extraction_f1 * 100).toFixed(1)) : 0;
    }
    return row;
  });

  const detGT = report.deterministic_rules_on_ground_truth;

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          AI Evaluation &amp; Benchmarking
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Measured results from the frozen evaluation manifest (<span className="font-mono">{report.total_eval_documents}</span> documents; manifest SHA-256{" "}
          <span className="font-mono">{report.manifest_sha256?.slice(0, 12)}</span>). Unavailable providers are explicitly marked <span className="font-mono">NOT_TESTED</span>.
        </p>
      </div>

      {/* Provider Status Cards */}
      <div className="grid gap-4 md:grid-cols-3">
        {providerList.map((p) => (
          <div key={p.provider} className="rounded-lg border border-slate-200 bg-white p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold capitalize text-slate-900">{p.provider}</span>
              <span
                className={
                  p.status === "TESTED"
                    ? "rounded bg-emerald-50 px-2 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-emerald-200"
                    : "rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600 ring-1 ring-slate-200"
                }
              >
                {p.status}
              </span>
            </div>
            <div className="mt-1 font-mono text-xs text-slate-500">{p.model_identifier}</div>
            {p.status === "TESTED" && p.extraction_metrics ? (
              <div className="mt-4 grid grid-cols-2 gap-3 text-xs tabular-nums">
                <div>
                  <div className="text-slate-500">Extraction F1</div>
                  <div className="text-lg font-semibold text-slate-900">
                    {pct(p.extraction_metrics.extraction_f1)}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Monetary Acc.</div>
                  <div className="text-lg font-semibold text-slate-900">
                    {pct(p.extraction_metrics.monetary_value_accuracy)}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Hallucination Rate</div>
                  <div className="font-semibold text-slate-800">
                    {pct(p.extraction_metrics.unsupported_value_generation_rate)}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Latency p50 / p95</div>
                  <div className="font-semibold text-slate-800">
                    {Math.round(p.operational_metrics?.latency_p50_ms || 0)} /{" "}
                    {Math.round(p.operational_metrics?.latency_p95_ms || 0)} ms
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-3 text-xs text-slate-600">
                {p.reason || "Provider was not configured when benchmark ran."}
              </p>
            )}
          </div>
        ))}
      </div>

      {/* Extraction vs Deterministic Rules Separation */}
      {detGT && (
        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">
            Deterministic Business-Rule Engine (Evaluated Independently on Ground-Truth Fields)
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Separates Python Decimal validation &amp; PO matching accuracy from upstream OCR/LLM extraction errors (n = {detGT.sample_size}).
          </p>
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5 tabular-nums">
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] text-slate-500">Exception Precision</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{pct(detGT.exception_detection_precision)}</div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] text-slate-500">Exception Recall</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{pct(detGT.exception_detection_recall)}</div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] text-slate-500">Duplicate Precision</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{pct(detGT.duplicate_detection_precision)}</div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] text-slate-500">Duplicate Recall</div>
              <div className="mt-1 text-lg font-semibold text-slate-900">{pct(detGT.duplicate_detection_recall)}</div>
            </div>
            <div className="rounded border border-slate-200 bg-slate-50 p-3">
              <div className="text-[11px] text-slate-500">False Approval Recs</div>
              <div className="mt-1 text-lg font-semibold text-emerald-700">{detGT.false_approval_recommendations}</div>
            </div>
          </div>
        </section>
      )}

      {/* Slice-by-Slice Comparison Chart */}
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">
          Extraction F1 (%) by Document Slice (Including Unseen Layout &amp; Unseen Vendors)
        </h2>
        <div className="mt-4 h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={sliceChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="slice" tick={{ fontSize: 12, fill: "#334155" }} />
              <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12, fill: "#475569" }} />
              <Tooltip formatter={(val: any) => `${val}%`} />
              <Legend />
              {testedProviders.map((p, idx) => (
                <Bar
                  key={p.provider}
                  dataKey={p.provider}
                  name={`${p.provider} (${p.model_identifier})`}
                  fill={idx === 0 ? "#1d4ed8" : idx === 1 ? "#0d9488" : "#475569"}
                  radius={[3, 3, 0, 0]}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      {/* Detailed Comparison Table */}
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Full Provider Metric Breakdown</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs tabular-nums">
            <thead className="border-b border-slate-200 text-slate-500 uppercase">
              <tr>
                <th scope="col" className="py-2 pr-4 font-medium">Metric</th>
                {providerList.map((p) => (
                  <th key={p.provider} scope="col" className="py-2 px-3 font-medium">
                    {p.provider} ({p.status})
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-slate-800">
              {[
                ["Field Exact Match", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.field_exact_match)],
                ["Normalized Field Accuracy", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.normalized_field_accuracy)],
                ["Monetary-Value Accuracy", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.monetary_value_accuracy)],
                ["Extraction Precision", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.extraction_precision)],
                ["Extraction Recall", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.extraction_recall)],
                ["Extraction F1", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.extraction_f1)],
                ["Line-Item Matching Accuracy", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.line_item_matching_accuracy)],
                ["Missing-Field Handling", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.missing_field_handling_accuracy)],
                ["Unsupported Value Gen. Rate", (p: ProviderEvaluationMetrics) => pct(p.extraction_metrics?.unsupported_value_generation_rate)],
                ["End-to-End Exception Recall", (p: ProviderEvaluationMetrics) => pct(p.deterministic_workflow_metrics?.exception_detection_recall)],
                ["False Approval Recommendations", (p: ProviderEvaluationMetrics) => p.status === "TESTED" ? String(p.deterministic_workflow_metrics?.false_approval_recommendations ?? 0) : "NOT_TESTED"],
                ["Human Review Referral Rate", (p: ProviderEvaluationMetrics) => pct(p.deterministic_workflow_metrics?.human_review_referral_rate)],
                ["Latency p50 / p95 (ms)", (p: ProviderEvaluationMetrics) => p.status === "TESTED" ? `${Math.round(p.operational_metrics?.latency_p50_ms || 0)} / ${Math.round(p.operational_metrics?.latency_p95_ms || 0)}` : "NOT_TESTED"],
              ].map(([label, getter]) => (
                <tr key={label as string}>
                  <td className="py-2.5 pr-4 font-medium text-slate-700">{label as string}</td>
                  {providerList.map((p) => (
                    <td key={p.provider} className="py-2.5 px-3 font-mono">
                      {p.status === "TESTED" ? (getter as (p: ProviderEvaluationMetrics) => string)(p) : "NOT_TESTED"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
