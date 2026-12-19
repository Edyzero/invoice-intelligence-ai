import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpDown, Download, Search } from "lucide-react";
import { api } from "../api/client";
import { formatMoney, SeverityBadge, StatusBadge } from "../components/StatusBadge";
import type { PaginatedDocuments } from "../types/api";

export function ExceptionsQueuePage() {
  const [data, setData] = useState<PaginatedDocuments | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [onlyExceptions, setOnlyExceptions] = useState(false);
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .listDocuments({
        search: search.trim() || undefined,
        status: statusFilter,
        severity: severityFilter,
        only_exceptions: onlyExceptions,
        sort_by: sortBy,
        sort_dir: sortDir,
        page,
        page_size: 12,
      })
      .then((res) => {
        if (active) {
          setData(res);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) setError(err instanceof Error ? err.message : "Failed to load queue.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [search, statusFilter, severityFilter, onlyExceptions, sortBy, sortDir, page]);

  const toggleSort = (col: string) => {
    if (sortBy === col) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortBy(col);
      setSortDir("desc");
    }
    setPage(1);
  };

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Exceptions &amp; Review Queue
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Search, filter, sort, review discrepancies, and safely export reviewed invoice records.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <a
            href={api.exportUrl("csv", statusFilter)}
            download
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
          <a
            href={api.exportUrl("json", statusFilter)}
            download
            className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Export JSON
          </a>
        </div>
      </div>

      {/* Filters */}
      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Search invoice #, vendor, PO #, or filename..."
            className="w-full rounded-md border border-slate-300 py-1.5 pl-9 pr-3 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
          />
        </div>

        <select
          aria-label="Filter by review status"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="ALL">All Statuses</option>
          <option value="NEEDS_HUMAN_REVIEW">Needs Review</option>
          <option value="READY_FOR_APPROVAL">Ready for Approval</option>
          <option value="APPROVED">Approved (Simulated)</option>
          <option value="REJECTED">Rejected</option>
          <option value="FAILED">Failed</option>
        </select>

        <select
          aria-label="Filter by severity"
          value={severityFilter}
          onChange={(e) => {
            setSeverityFilter(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="ALL">All Severities</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
          <option value="NONE">None</option>
        </select>

        <label className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={onlyExceptions}
            onChange={(e) => {
              setOnlyExceptions(e.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 rounded border-slate-300 text-blue-700"
          />
          <span>Exceptions only</span>
        </label>
      </div>

      {error && (
        <div role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
          {error}
        </div>
      )}

      {/* Table */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">
                  <button type="button" onClick={() => toggleSort("filename")} className="inline-flex items-center gap-1 hover:text-slate-800">
                    Invoice / File <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th scope="col" className="px-4 py-3 font-medium">
                  <button type="button" onClick={() => toggleSort("vendor_name")} className="inline-flex items-center gap-1 hover:text-slate-800">
                    Vendor <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th scope="col" className="px-4 py-3 font-medium">PO #</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">
                  <button type="button" onClick={() => toggleSort("total")} className="inline-flex items-center gap-1 hover:text-slate-800">
                    Total <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th scope="col" className="px-4 py-3 font-medium">
                  <button type="button" onClick={() => toggleSort("severity")} className="inline-flex items-center gap-1 hover:text-slate-800">
                    Severity <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th scope="col" className="px-4 py-3 font-medium">Exceptions</th>
                <th scope="col" className="px-4 py-3 font-medium">
                  <button type="button" onClick={() => toggleSort("status")} className="inline-flex items-center gap-1 hover:text-slate-800">
                    Status <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-sm text-slate-500">
                    Loading queue...
                  </td>
                </tr>
              ) : !data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-sm text-slate-500">
                    No invoices match the current filter criteria.
                  </td>
                </tr>
              ) : (
                data.items.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-mono text-xs font-semibold text-slate-900">
                        {doc.invoice_number || "— (missing)"}
                      </div>
                      <div className="text-xs text-slate-500">{doc.filename}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-800">{doc.vendor_name || "—"}</td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-700">
                      {doc.po_number || "—"}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-xs font-medium text-slate-900 tabular-nums">
                      {formatMoney(doc.total, doc.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <SeverityBadge severity={doc.highest_severity} />
                    </td>
                    <td className="px-4 py-3">
                      {doc.exception_codes.length === 0 ? (
                        <span className="text-xs text-slate-400">None</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {doc.exception_codes.slice(0, 2).map((c, idx) => (
                            <span
                              key={`${c}-${idx}`}
                              className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-700"
                            >
                              {c}
                            </span>
                          ))}
                          {doc.exception_codes.length > 2 && (
                            <span className="text-[10px] text-slate-500">
                              +{doc.exception_codes.length - 2}
                            </span>
                          )}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/review/${doc.id}`}
                        className="rounded-md bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                      >
                        Review
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {data && data.total > 0 && (
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
            <span className="tabular-nums">
              Showing page {data.page} of {data.total_pages} ({data.total} total document(s))
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
