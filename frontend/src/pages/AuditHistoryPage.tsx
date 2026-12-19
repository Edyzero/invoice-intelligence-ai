import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { api } from "../api/client";
import type { PaginatedAudit } from "../types/api";

export function AuditHistoryPage() {
  const [data, setData] = useState<PaginatedAudit | null>(null);
  const [loading, setLoading] = useState(true);
  const [eventType, setEventType] = useState("ALL");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    let active = true;
    setLoading(true);
    api
      .listAudit({
        event_type: eventType,
        search: search.trim() || undefined,
        page,
        page_size: 20,
      })
      .then((res) => {
        if (active) setData(res);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [eventType, search, page]);

  return (
    <div className="mx-auto max-w-7xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Audit History</h1>
        <p className="mt-1 text-sm text-slate-600">
          Immutable operational log of document processing runs, models used, human corrections, revisions, and approval/rejection decisions.
        </p>
      </div>

      <div className="grid gap-3 rounded-lg border border-slate-200 bg-white p-4 sm:grid-cols-3">
        <div className="relative sm:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Filter by filename, actor, or event..."
            className="w-full rounded-md border border-slate-300 py-1.5 pl-9 pr-3 text-sm text-slate-900"
          />
        </div>
        <select
          aria-label="Filter by audit event type"
          value={eventType}
          onChange={(e) => {
            setEventType(e.target.value);
            setPage(1);
          }}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700"
        >
          <option value="ALL">All Event Types</option>
          <option value="DOCUMENT_PROCESSED">Document Processed</option>
          <option value="FIELDS_CORRECTED">Human Field Corrections</option>
          <option value="REVIEW_APPROVED">Simulated Approvals</option>
          <option value="REVIEW_REJECTED">Rejections</option>
          <option value="DOCUMENT_REPROCESSED">Reprocessed</option>
        </select>
      </div>

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
              <tr>
                <th scope="col" className="px-4 py-3 font-medium">Timestamp</th>
                <th scope="col" className="px-4 py-3 font-medium">Event</th>
                <th scope="col" className="px-4 py-3 font-medium">Document</th>
                <th scope="col" className="px-4 py-3 font-medium">Actor</th>
                <th scope="col" className="px-4 py-3 font-medium">Model</th>
                <th scope="col" className="px-4 py-3 font-medium">Rev</th>
                <th scope="col" className="px-4 py-3 text-right font-medium">Duration</th>
                <th scope="col" className="px-4 py-3 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 tabular-nums">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-sm text-slate-500">
                    Loading audit trail...
                  </td>
                </tr>
              ) : !data || data.items.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-8 text-center text-sm text-slate-500">
                    No audit events recorded yet.
                  </td>
                </tr>
              ) : (
                data.items.map((evt) => (
                  <tr key={evt.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-2.5 font-mono text-slate-600 whitespace-nowrap">
                      {new Date(evt.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-800">
                        {evt.event_type}
                      </span>
                    </td>
                    <td className="px-4 py-2.5">
                      {evt.document_id ? (
                        <Link
                          to={`/review/${evt.document_id}`}
                          className="font-medium text-blue-700 hover:underline"
                        >
                          {evt.filename || evt.document_id.slice(0, 8)}
                        </Link>
                      ) : (
                        evt.filename || "—"
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-slate-700">{evt.actor}</td>
                    <td className="px-4 py-2.5 font-mono text-slate-600">
                      {evt.model_identifier || evt.provider_name || "—"}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-700">
                      {evt.revision ? `v${evt.revision}` : "—"}
                    </td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-600">
                      {evt.duration_ms != null ? `${evt.duration_ms} ms` : "—"}
                    </td>
                    <td className="max-w-xs truncate px-4 py-2.5 font-mono text-[11px] text-slate-600" title={JSON.stringify(evt.details)}>
                      {JSON.stringify(evt.details)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {data && data.total > 0 && (
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-600">
            <span>
              Page {data.page} of {data.total_pages} ({data.total} event(s))
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded border border-slate-300 bg-white px-2.5 py-1 font-medium text-slate-700 disabled:opacity-40"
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
