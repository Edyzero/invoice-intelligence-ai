import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Copy,
  FileText,
  Upload,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api/client";
import type { DashboardMetrics, ProviderStatus } from "../types/api";

export function DashboardPage() {
  const [metrics, setMetrics] = useState<DashboardMetrics | null>(null);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all([api.getDashboard(), api.getProviders()])
      .then(([m, p]) => {
        if (!active) return;
        setMetrics(m);
        setProviders(p);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load dashboard.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-56 animate-pulse rounded bg-slate-200" />
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 animate-pulse rounded-lg border border-slate-200 bg-white" />
          ))}
        </div>
      </div>
    );
  }

  if (error || !metrics) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error || "Unable to load operational metrics."}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Operations Dashboard
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Live invoice processing, purchase-order reconciliation, and exception telemetry calculated directly from stored records.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Link
            to="/exceptions"
            className="rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            View Queue
          </Link>
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 rounded-md bg-blue-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            <Upload className="h-4 w-4" />
            Process Invoices
          </Link>
        </div>
      </div>

      {/* KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Total Documents Processed
            </span>
            <FileText className="h-4 w-4 text-blue-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-slate-900 tabular-nums">
            {metrics.total_documents}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Success rate:{" "}
            <span className="font-medium text-slate-700 tabular-nums">
              {metrics.processing_success_rate.toFixed(1)}%
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Invoice Value by Currency
            </span>
            <Activity className="h-4 w-4 text-teal-600" />
          </div>
          {metrics.total_value_by_currency.length === 0 ? (
            <div className="mt-2 text-sm text-slate-500">No invoices processed yet</div>
          ) : (
            <div className="mt-2 space-y-1">
              {metrics.total_value_by_currency.map((item) => (
                <div
                  key={item.currency}
                  className="flex items-baseline justify-between text-sm tabular-nums"
                >
                  <span className="font-medium text-slate-600">{item.currency}</span>
                  <span className="text-base font-semibold text-slate-900">
                    {Number(item.total).toLocaleString("en-US", {
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Requiring Human Review
            </span>
            <AlertTriangle className="h-4 w-4 text-amber-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-slate-900 tabular-nums">
            {metrics.documents_requiring_review}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Duplicate detections:{" "}
            <span className="font-medium text-rose-700 tabular-nums">
              {metrics.duplicate_detections}
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Average Processing Latency
            </span>
            <Clock className="h-4 w-4 text-slate-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-slate-900 tabular-nums">
            {metrics.average_latency_ms > 0 ? `${Math.round(metrics.average_latency_ms)} ms` : "—"}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            End-to-end LangGraph pipeline
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Simulated Approvals
            </span>
            <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-slate-900 tabular-nums">
            {metrics.status_breakdown["APPROVED"] || 0}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Rejected: {metrics.status_breakdown["REJECTED"] || 0} · Ready:{" "}
            {metrics.status_breakdown["READY_FOR_APPROVAL"] || 0}
          </div>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-500">
              Duplicate Detections
            </span>
            <Copy className="h-4 w-4 text-rose-600" />
          </div>
          <div className="mt-2 text-3xl font-semibold text-slate-900 tabular-nums">
            {metrics.duplicate_detections}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Exact SHA-256 &amp; semantic checks
          </div>
        </div>
      </div>

      {/* Empty CTA when fresh */}
      {metrics.total_documents === 0 && (
        <div className="rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
          <h2 className="text-base font-semibold text-slate-900">No invoices processed yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-600">
            Upload a PDF, PNG, or JPEG invoice—or run one of the 16 built-in synthetic sample scenarios—to populate live analytics and review workflows.
          </p>
          <Link
            to="/upload"
            className="mt-4 inline-flex items-center gap-2 rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
          >
            <Upload className="h-4 w-4" />
            Go to Document Upload
          </Link>
        </div>
      )}

      {/* Charts Row */}
      {metrics.total_documents > 0 && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-lg border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-slate-900">Processing Activity</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Daily volume of processed invoices, exception flags, and simulated approvals.
            </p>
            <div className="mt-4 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={metrics.processing_activity}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 12, fill: "#475569" }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#475569" }} />
                  <Tooltip />
                  <Bar dataKey="processed" name="Processed" fill="#1d4ed8" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="exceptions" name="With Exceptions" fill="#d97706" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="approved" name="Approved" fill="#0d9488" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="rounded-lg border border-slate-200 bg-white p-5">
            <h2 className="text-sm font-semibold text-slate-900">Exception Distribution</h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Deterministic validation findings across processed invoices.
            </p>
            {metrics.exception_distribution.length === 0 ? (
              <div className="flex h-64 items-center justify-center text-sm text-slate-500">
                No validation exceptions recorded yet.
              </div>
            ) : (
              <div className="mt-4 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={metrics.exception_distribution.slice(0, 8).map((d) => ({
                      ...d,
                      label: d.code
                        .toLowerCase()
                        .replace(/_/g, " ")
                        .replace(/\b\w/g, (ch) => ch.toUpperCase()),
                    }))}
                    layout="vertical"
                    margin={{ left: 10, right: 16 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" allowDecimals={false} tick={{ fontSize: 12, fill: "#475569" }} />
                    <YAxis
                      type="category"
                      dataKey="label"
                      width={185}
                      tick={{ fontSize: 11, fill: "#334155" }}
                    />
                    <Tooltip />
                    <Bar dataKey="count" name="Count" fill="#0f766e" radius={[0, 3, 3, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>
        </div>
      )}

      {/* Model Usage & Provider Status */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Model &amp; Provider Usage</h2>
          {metrics.model_usage.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">No model runs recorded yet.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                  <tr>
                    <th scope="col" className="pb-2 font-medium">Provider</th>
                    <th scope="col" className="pb-2 font-medium">Model</th>
                    <th scope="col" className="pb-2 text-right font-medium">Docs</th>
                    <th scope="col" className="pb-2 text-right font-medium">Avg Latency</th>
                    <th scope="col" className="pb-2 text-right font-medium">Tokens</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 tabular-nums">
                  {metrics.model_usage.map((u) => (
                    <tr key={`${u.provider}-${u.model_identifier}`}>
                      <td className="py-2.5 font-medium text-slate-900">{u.provider}</td>
                      <td className="py-2.5 font-mono text-xs text-slate-600">{u.model_identifier}</td>
                      <td className="py-2.5 text-right text-slate-900">{u.documents}</td>
                      <td className="py-2.5 text-right text-slate-700">{Math.round(u.avg_latency_ms)} ms</td>
                      <td className="py-2.5 text-right text-slate-700">
                        {u.total_tokens > 0 ? u.total_tokens.toLocaleString() : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Configured Extraction Providers</h2>
          <div className="mt-3 space-y-2.5">
            {providers
              .filter((p) => p.name !== "fixture")
              .map((p) => (
                <div
                  key={p.name}
                  className="flex items-start justify-between gap-3 rounded-md border border-slate-200 bg-slate-50/70 px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-slate-900">{p.display_name}</span>
                      <span className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                        {p.mode}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-slate-600">{p.reason}</p>
                  </div>
                  <span
                    className={
                      p.available
                        ? "shrink-0 rounded-md bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-emerald-200"
                        : "shrink-0 rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 ring-1 ring-slate-200"
                    }
                  >
                    {p.available ? "Available" : "Unavailable"}
                  </span>
                </div>
              ))}
          </div>
        </section>
      </div>
    </div>
  );
}
