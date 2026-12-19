import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useOutletContext, useParams } from "react-router-dom";
import * as Tabs from "@radix-ui/react-tabs";
import clsx from "clsx";
import {
  AlertOctagon,
  AlertTriangle,
  CheckCircle2,
  Copy,
  FileWarning,
  Loader2,
  RefreshCw,
  Save,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { api, type PilotSession } from "../api/client";
import { DocumentViewer } from "../components/DocumentViewer";
import { formatMoney, SeverityBadge, StatusBadge } from "../components/StatusBadge";
import type {
  DocumentDetail,
  DocumentListItem,
  ExtractedInvoiceData,
  ProviderStatus,
} from "../types/api";

const SCALAR_FIELDS: Array<{ key: keyof Omit<ExtractedInvoiceData, "line_items">; label: string; mono?: boolean }> = [
  { key: "invoice_number", label: "Invoice Number", mono: true },
  { key: "vendor_name", label: "Vendor Name" },
  { key: "vendor_id", label: "Vendor ID", mono: true },
  { key: "po_number", label: "Purchase Order #", mono: true },
  { key: "invoice_date", label: "Invoice Date", mono: true },
  { key: "due_date", label: "Due Date", mono: true },
  { key: "currency", label: "Currency", mono: true },
  { key: "subtotal", label: "Subtotal", mono: true },
  { key: "discounts", label: "Discounts", mono: true },
  { key: "tax", label: "Tax / VAT", mono: true },
  { key: "total", label: "Invoice Total", mono: true },
];

export function InvoiceReviewPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { actor, role } = useOutletContext<PilotSession>();
  const canReview = ["admin", "reviewer"].includes(role);
  const canProcess = ["admin", "operator"].includes(role);

  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [recentDocs, setRecentDocs] = useState<DocumentListItem[]>([]);
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [draft, setDraft] = useState<ExtractedInvoiceData | null>(null);
  const [activeField, setActiveField] = useState<string | null>(null);

  const [reviewerName, setReviewerName] = useState("Operations Analyst");
  const [reviewNotes, setReviewNotes] = useState("");
  const [reprocessProvider, setReprocessProvider] = useState("deterministic");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [feedback, setFeedback] = useState<{ type: "ok" | "error"; text: string } | null>(null);

  const loadDocument = useCallback(async (docId: string) => {
    setLoading(true);
    setFeedback(null);
    try {
      const detail = await api.getDocument(docId);
      setDoc(detail);
      setDraft(structuredClone(detail.extracted_data));
      setReprocessProvider(detail.provider_used);
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to load invoice.",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    Promise.all([api.listDocuments({ page: 1, page_size: 25 }), api.getProviders()])
      .then(([listRes, provs]) => {
        setRecentDocs(listRes.items);
        setProviders(provs.filter((p) => p.name !== "fixture"));
        if (id) {
          loadDocument(id);
        } else if (listRes.items.length > 0) {
          navigate(`/review/${listRes.items[0].id}`, { replace: true });
        } else {
          setLoading(false);
        }
      })
      .catch(() => setLoading(false));
  }, [id, loadDocument, navigate]);

  const handleFieldChange = (
    key: keyof Omit<ExtractedInvoiceData, "line_items">,
    value: string
  ) => {
    setDraft((prev) => (prev ? { ...prev, [key]: value.trim() === "" ? null : value } : prev));
  };

  const handleLineChange = (idx: number, field: string, value: string) => {
    setDraft((prev) => {
      if (!prev) return prev;
      const items = prev.line_items.map((item, i) =>
        i === idx ? { ...item, [field]: value.trim() === "" ? null : value } : item
      );
      return { ...prev, line_items: items };
    });
  };

  const handleSaveCorrections = async () => {
    if (!doc || !draft) return;
    setSaving(true);
    setFeedback(null);
    try {
      const updated = await api.updateFields(doc.id, {
        reviewer_name: reviewerName.trim() || "Operations Analyst",
        notes: reviewNotes.trim() || "Manual field correction via review console",
        extracted_data: draft,
      });
      setDoc(updated);
      setDraft(structuredClone(updated.extracted_data));
      setFeedback({
        type: "ok",
        text: `Saved revision v${updated.revision} and re-ran deterministic validation (${updated.validation.exceptions.length} remaining exception(s)).`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to save corrections.",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleDecision = async (action: "APPROVED" | "REJECTED") => {
    if (!doc) return;
    setDeciding(true);
    setFeedback(null);
    try {
      const updated = await api.submitReview(doc.id, {
        action,
        reviewer_name: reviewerName.trim() || "Operations Analyst",
        notes: reviewNotes.trim() || undefined,
      });
      setDoc(updated);
      setFeedback({
        type: "ok",
        text:
          action === "APPROVED"
            ? "Simulated invoice processing approved and logged in audit trail."
            : "Simulated invoice processing rejected and logged in audit trail.",
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to submit decision.",
      });
    } finally {
      setDeciding(false);
    }
  };

  const handleStage = async () => {
    if (!doc) return;
    setDeciding(true);
    try {
      const { receipt } = await api.stageErp(doc);
      setFeedback({ type: "ok", text: `Staged in simulated ERP. Receipt ${receipt}` });
    } catch (err) {
      setFeedback({ type: "error", text: err instanceof Error ? err.message : "Staging failed." });
    } finally {
      setDeciding(false);
    }
  };

  const handleReprocess = async () => {
    if (!doc) return;
    setReprocessing(true);
    setFeedback(null);
    try {
      const updated = await api.reprocessDocument(doc.id, reprocessProvider);
      setDoc(updated);
      setDraft(structuredClone(updated.extracted_data));
      setFeedback({
        type: "ok",
        text: `Reprocessed with ${updated.provider_used} (${updated.model_identifier}) -> revision v${updated.revision}.`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text: err instanceof Error ? err.message : "Reprocess failed.",
      });
    } finally {
      setReprocessing(false);
    }
  };

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center">
        <Loader2 className="h-6 w-6 animate-spin text-blue-700" />
      </div>
    );
  }

  if (!doc || !draft) {
    return (
      <div className="mx-auto max-w-2xl rounded-lg border border-dashed border-slate-300 bg-white p-8 text-center">
        <FileWarning className="mx-auto h-10 w-10 text-slate-400" />
        <h1 className="mt-3 text-lg font-semibold text-slate-900">No Invoice Selected</h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload an invoice or process one of the built-in synthetic samples to open the split-screen review workbench.
        </p>
        <Link
          to="/upload"
          className="mt-4 inline-flex rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800"
        >
          Go to Document Upload
        </Link>
      </div>
    );
  }

  const evidenceMap = new Map(doc.evidence.map((e) => [e.field, e]));

  return (
    <div className="mx-auto max-w-[1600px] space-y-4">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-lg font-semibold text-slate-900">{doc.filename}</h1>
              <StatusBadge status={doc.status} />
              <SeverityBadge severity={doc.validation.highest_severity} />
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600">
                rev v{doc.revision}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Provider: <span className="font-medium text-slate-700">{doc.provider_used}</span> (
              <span className="font-mono">{doc.model_identifier}</span>) · {doc.processing_ms} ms · SHA-256:{" "}
              <span className="font-mono">{doc.sha256.slice(0, 12)}</span>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {recentDocs.length > 1 && (
            <select
              aria-label="Switch invoice"
              value={doc.id}
              onChange={(e) => navigate(`/review/${e.target.value}`)}
              className="max-w-[220px] rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
            >
              {recentDocs.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.invoice_number || item.filename} ({item.status})
                </option>
              ))}
            </select>
          )}

          <div className="flex items-center gap-1.5">
            <select
              aria-label="Select provider to reprocess"
              value={reprocessProvider}
              onChange={(e) => setReprocessProvider(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-700"
            >
              {providers.map((p) => (
                <option key={p.name} value={p.name} disabled={!p.available}>
                  {p.name} ({p.available ? p.model_identifier : "unavailable"})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleReprocess}
              disabled={!canProcess || reprocessing}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={clsx("h-3.5 w-3.5", reprocessing && "animate-spin")} />
              Reprocess
            </button>
          </div>
        </div>
      </div>

      {/* Security / Prompt-Injection Banner */}
      {doc.validation.prompt_injection_signals.length > 0 && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-lg border border-rose-300 bg-rose-50 p-3.5 text-sm text-rose-900"
        >
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" />
          <div>
            <div className="font-semibold">
              Prompt-Injection Attempt Detected &amp; Neutralized
            </div>
            <p className="mt-0.5 text-xs text-rose-800">
              Untrusted document text contained instruction-like directives (
              <span className="font-mono">{doc.validation.prompt_injection_signals.join("; ")}</span>
              ). Directives were ignored; authoritative deterministic validation and human review remain enforced.
            </p>
          </div>
        </div>
      )}

      {feedback && (
        <div
          role="status"
          className={clsx(
            "rounded-lg border px-4 py-2.5 text-sm",
            feedback.type === "ok"
              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
              : "border-rose-200 bg-rose-50 text-rose-900"
          )}
        >
          {feedback.text}
        </div>
      )}

      {/* Split-Screen Workbench */}
      <div className="grid gap-5 xl:grid-cols-12">
        {/* Left: Original Document Viewer */}
        <div className="xl:col-span-6 xl:h-[780px]">
          <DocumentViewer
            pages={doc.pages}
            evidence={doc.evidence}
            activeField={activeField}
            onSelectField={setActiveField}
          />
        </div>

        {/* Right: Editable Extraction, Validation, PO Comparison, Review Controls */}
        <div className="flex flex-col rounded-lg border border-slate-200 bg-white xl:col-span-6 xl:h-[780px]">
          <Tabs.Root defaultValue="fields" className="flex min-h-0 flex-1 flex-col">
            <Tabs.List className="flex border-b border-slate-200 bg-slate-50 px-3 pt-2 text-xs font-medium">
              <Tabs.Trigger
                value="fields"
                className="border-b-2 border-transparent px-3 py-2 text-slate-600 data-[state=active]:border-blue-700 data-[state=active]:text-blue-700"
              >
                Extracted Fields
              </Tabs.Trigger>
              <Tabs.Trigger
                value="validation"
                className="border-b-2 border-transparent px-3 py-2 text-slate-600 data-[state=active]:border-blue-700 data-[state=active]:text-blue-700"
              >
                Validation ({doc.validation.exceptions.length})
              </Tabs.Trigger>
              <Tabs.Trigger
                value="po"
                className="border-b-2 border-transparent px-3 py-2 text-slate-600 data-[state=active]:border-blue-700 data-[state=active]:text-blue-700"
              >
                PO Match
              </Tabs.Trigger>
              <Tabs.Trigger
                value="workflow"
                className="border-b-2 border-transparent px-3 py-2 text-slate-600 data-[state=active]:border-blue-700 data-[state=active]:text-blue-700"
              >
                Trace &amp; Raw Output
              </Tabs.Trigger>
            </Tabs.List>

            {/* Tab 1: Editable Fields */}
            <Tabs.Content value="fields" className="flex-1 overflow-y-auto p-4 space-y-5">
              <div className="flex items-center justify-between">
                <p className="text-xs text-slate-500">
                  Click any field to highlight its source evidence box on the invoice. Edit values and save to re-run deterministic validation.
                </p>
                <button
                  type="button"
                  disabled={!canReview || saving}
                  onClick={handleSaveCorrections}
                  className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-800 disabled:opacity-50"
                >
                  {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
                  Save Corrections
                </button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                {SCALAR_FIELDS.map(({ key, label, mono }) => {
                  const ev = evidenceMap.get(key);
                  const isFocused = activeField === key;
                  return (
                    <div
                      key={key}
                      onMouseEnter={() => setActiveField(key)}
                      className={clsx(
                        "rounded-md border p-2.5 transition-colors",
                        isFocused ? "border-blue-500 bg-blue-50/30" : "border-slate-200 bg-white"
                      )}
                    >
                      <div className="flex items-center justify-between">
                        <label
                          htmlFor={`field-${key}`}
                          className="text-xs font-medium text-slate-700"
                        >
                          {label}
                        </label>
                        {ev?.bbox ? (
                          <span className="text-[10px] font-medium text-teal-700">
                            p.{ev.page_number} · {Math.round(ev.confidence * 100)}%
                          </span>
                        ) : (
                          <span className="text-[10px] text-slate-400">ungrounded</span>
                        )}
                      </div>
                      <input
                        id={`field-${key}`}
                        type="text"
                        value={draft[key] ?? ""}
                        onFocus={() => setActiveField(key)}
                        onChange={(e) => handleFieldChange(key, e.target.value)}
                        placeholder="null (missing)"
                        className={clsx(
                          "mt-1 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-sm text-slate-900 focus:border-blue-600 focus:outline-none focus:ring-1 focus:ring-blue-600",
                          mono && "font-mono tabular-nums"
                        )}
                      />
                    </div>
                  );
                })}
              </div>

              {/* Line Items Table */}
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Line Items ({draft.line_items.length})
                </h3>
                {draft.line_items.length === 0 ? (
                  <p className="mt-2 text-xs text-slate-500">No line items extracted.</p>
                ) : (
                  <div className="mt-2 overflow-x-auto rounded-md border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-600">
                        <tr>
                          <th scope="col" className="px-2.5 py-2 font-medium">Description</th>
                          <th scope="col" className="w-16 px-2 py-2 font-medium">Qty</th>
                          <th scope="col" className="w-24 px-2 py-2 font-medium">Unit Price</th>
                          <th scope="col" className="w-24 px-2 py-2 font-medium">Line Total</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200">
                        {draft.line_items.map((li, idx) => (
                          <tr key={idx}>
                            <td className="px-2 py-1.5">
                              <input
                                type="text"
                                aria-label={`Line ${idx + 1} description`}
                                value={li.description ?? ""}
                                onChange={(e) => handleLineChange(idx, "description", e.target.value)}
                                className="w-full rounded border border-slate-200 px-1.5 py-1 text-xs"
                              />
                            </td>
                            <td className="px-2 py-1.5">
                              <input
                                type="text"
                                aria-label={`Line ${idx + 1} quantity`}
                                value={li.quantity ?? ""}
                                onChange={(e) => handleLineChange(idx, "quantity", e.target.value)}
                                className="w-full rounded border border-slate-200 px-1.5 py-1 font-mono text-xs tabular-nums"
                              />
                            </td>
                            <td className="px-2 py-1.5">
                              <input
                                type="text"
                                aria-label={`Line ${idx + 1} unit price`}
                                value={li.unit_price ?? ""}
                                onChange={(e) => handleLineChange(idx, "unit_price", e.target.value)}
                                className="w-full rounded border border-slate-200 px-1.5 py-1 font-mono text-xs tabular-nums"
                              />
                            </td>
                            <td className="px-2 py-1.5">
                              <input
                                type="text"
                                aria-label={`Line ${idx + 1} line total`}
                                value={li.line_total ?? ""}
                                onChange={(e) => handleLineChange(idx, "line_total", e.target.value)}
                                className="w-full rounded border border-slate-200 px-1.5 py-1 font-mono text-xs tabular-nums"
                              />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </Tabs.Content>

            {/* Tab 2: Deterministic Validation & Discrepancies */}
            <Tabs.Content value="validation" className="flex-1 overflow-y-auto p-4 space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[11px] font-medium uppercase text-slate-500">
                    Computed Subtotal
                  </div>
                  <div className="mt-1 font-mono text-sm font-semibold text-slate-900 tabular-nums">
                    {formatMoney(doc.validation.computed_subtotal, doc.extracted_data.currency)}
                  </div>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[11px] font-medium uppercase text-slate-500">
                    Computed Total
                  </div>
                  <div className="mt-1 font-mono text-sm font-semibold text-slate-900 tabular-nums">
                    {formatMoney(doc.validation.computed_total, doc.extracted_data.currency)}
                  </div>
                </div>
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[11px] font-medium uppercase text-slate-500">
                    Recommendation
                  </div>
                  <div className="mt-1 text-xs font-semibold text-slate-900">
                    {doc.validation.recommended_action.replace(/_/g, " ")}
                  </div>
                </div>
              </div>

              {doc.validation.duplicates.length > 0 && (
                <div className="rounded-md border border-rose-200 bg-rose-50 p-3.5">
                  <div className="flex items-center gap-2 text-sm font-semibold text-rose-900">
                    <Copy className="h-4 w-4" />
                    Duplicate Invoice Detection ({doc.validation.duplicates.length})
                  </div>
                  <ul className="mt-2 space-y-1.5 text-xs text-rose-800">
                    {doc.validation.duplicates.map((dup) => (
                      <li key={dup.matched_document_id} className="flex items-center justify-between gap-2">
                        <span>
                          <span className="font-mono font-semibold">{dup.match_type}</span>:{" "}
                          {dup.similarity_note}
                        </span>
                        <Link
                          to={`/review/${dup.matched_document_id}`}
                          className="shrink-0 font-medium text-rose-900 underline"
                        >
                          View Original
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {doc.validation.exceptions.length === 0 ? (
                <div className="flex items-center gap-2.5 rounded-md border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
                  <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  <div>
                    <div className="font-semibold">All deterministic validation checks passed</div>
                    <p className="text-xs text-emerald-800">
                      Arithmetic, tax, currency, dates, vendor master, duplicate check, and PO matching are all within tolerance.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="space-y-2.5">
                  {doc.validation.exceptions.map((exc, i) => (
                    <div
                      key={`${exc.code}-${i}`}
                      className="rounded-md border border-slate-200 bg-white p-3.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          {exc.severity === "CRITICAL" ? (
                            <AlertOctagon className="h-4 w-4 text-rose-600" />
                          ) : (
                            <AlertTriangle className="h-4 w-4 text-amber-600" />
                          )}
                          <span className="font-mono text-xs font-semibold text-slate-900">
                            {exc.code}
                          </span>
                        </div>
                        <SeverityBadge severity={exc.severity} />
                      </div>
                      <p className="mt-1.5 text-sm text-slate-700">{exc.message}</p>
                      {(exc.expected || exc.actual) && (
                        <div className="mt-2 flex flex-wrap gap-4 font-mono text-xs text-slate-600">
                          {exc.expected && (
                            <span>
                              Expected: <strong className="text-slate-900">{exc.expected}</strong>
                            </span>
                          )}
                          {exc.actual && (
                            <span>
                              Actual: <strong className="text-rose-700">{exc.actual}</strong>
                            </span>
                          )}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </Tabs.Content>

            {/* Tab 3: PO Comparison */}
            <Tabs.Content value="po" className="flex-1 overflow-y-auto p-4 space-y-4">
              {!doc.validation.po_match.matched ? (
                <div className="rounded-md border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
                  <div className="font-semibold">No Matching Purchase Order</div>
                  <p className="mt-1 text-xs">{doc.validation.po_match.summary}</p>
                </div>
              ) : (
                <>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3.5 text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-sm font-semibold text-slate-900">
                        {doc.validation.po_match.po_number}
                      </span>
                      <span className="rounded bg-blue-50 px-2 py-0.5 font-medium text-blue-700">
                        {doc.validation.po_match.po_status}
                      </span>
                    </div>
                    <p className="text-slate-700">
                      Vendor: <strong>{doc.validation.po_match.po_vendor_name}</strong> (
                      {doc.validation.po_match.po_vendor_code})
                    </p>
                    <p className="font-mono text-slate-700 tabular-nums">
                      PO Subtotal: {formatMoney(doc.validation.po_match.po_subtotal, doc.validation.po_match.po_currency)} ·
                      Tax: {formatMoney(doc.validation.po_match.po_tax, doc.validation.po_match.po_currency)} ·
                      Total: <strong>{formatMoney(doc.validation.po_match.po_total, doc.validation.po_match.po_currency)}</strong>
                    </p>
                  </div>

                  <div className="overflow-x-auto rounded-md border border-slate-200">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-50 text-slate-600">
                        <tr>
                          <th scope="col" className="px-2.5 py-2 font-medium">Item</th>
                          <th scope="col" className="px-2 py-2 text-right font-medium">PO Qty</th>
                          <th scope="col" className="px-2 py-2 text-right font-medium">Inv Qty</th>
                          <th scope="col" className="px-2 py-2 text-right font-medium">PO Price</th>
                          <th scope="col" className="px-2 py-2 text-right font-medium">Inv Price</th>
                          <th scope="col" className="px-2 py-2 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 tabular-nums">
                        {doc.validation.po_match.line_comparisons.map((row, idx) => (
                          <tr key={idx}>
                            <td className="px-2.5 py-2 text-slate-900">{row.description}</td>
                            <td className="px-2 py-2 text-right font-mono">{row.po_quantity ?? "—"}</td>
                            <td className="px-2 py-2 text-right font-mono">{row.invoice_quantity ?? "—"}</td>
                            <td className="px-2 py-2 text-right font-mono">{row.po_unit_price ?? "—"}</td>
                            <td className="px-2 py-2 text-right font-mono">{row.invoice_unit_price ?? "—"}</td>
                            <td className="px-2 py-2">
                              <span
                                className={clsx(
                                  "rounded px-1.5 py-0.5 text-[10px] font-semibold",
                                  row.status === "MATCH"
                                    ? "bg-emerald-50 text-emerald-700"
                                    : "bg-amber-100 text-amber-900"
                                )}
                              >
                                {row.status}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </Tabs.Content>

            {/* Tab 4: LangGraph Trace & Raw Model Output */}
            <Tabs.Content value="workflow" className="flex-1 overflow-y-auto p-4 space-y-4">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  LangGraph Execution Trace (Thread: {doc.workflow_thread_id?.slice(0, 8)})
                </h3>
                <ol className="mt-2 space-y-1.5">
                  {doc.workflow_trace.map((step, idx) => (
                    <li
                      key={`${step.node}-${idx}`}
                      className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-slate-900">{step.node}</span>
                        <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-slate-600 ring-1 ring-slate-200">
                          {step.status}
                        </span>
                      </div>
                      <span className="font-mono text-slate-500 tabular-nums">{step.duration_ms} ms</span>
                    </li>
                  ))}
                </ol>
              </div>

              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Verbatim Raw Provider Output (Separated from Validated Data)
                </h3>
                <pre className="mt-2 max-h-72 overflow-auto rounded-md border border-slate-200 bg-slate-900 p-3 font-mono text-[11px] text-slate-100">
                  {JSON.stringify(doc.raw_model_output, null, 2)}
                </pre>
              </div>
            </Tabs.Content>
          </Tabs.Root>

          {/* Persistent Human Review Action Footer */}
          <div className="border-t border-slate-200 bg-slate-50 p-4 space-y-3">
            <div className="grid gap-2.5 sm:grid-cols-2">
              <div>
                <label htmlFor="reviewer-name" className="block text-[11px] font-medium text-slate-600">
                  Reviewer Name
                </label>
                <input
                  id="reviewer-name"
                  type="text"
                  value={actor || reviewerName}
                  readOnly={!!actor}
                  onChange={(e) => setReviewerName(e.target.value)}
                  className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                />
              </div>
              <div>
                <label htmlFor="review-notes" className="block text-[11px] font-medium text-slate-600">
                  Review / Audit Notes
                </label>
                <input
                  id="review-notes"
                  type="text"
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  placeholder="Optional justification for approval, rejection, or edits"
                  className="mt-0.5 w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900"
                />
              </div>
            </div>

            {doc.status === "APPROVED" && canReview && (
              <button type="button" onClick={handleStage} disabled={deciding || saving || reprocessing}
                className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 disabled:opacity-50">
                Stage approved revision in simulated ERP
              </button>
            )}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] text-slate-500">
                Simulated human decision only — never initiates real payments.
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={!canReview || deciding}
                  onClick={() => handleDecision("REJECTED")}
                  className="inline-flex items-center gap-1.5 rounded-md border border-rose-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50"
                >
                  <XCircle className="h-4 w-4" />
                  Reject
                </button>
                <button
                  type="button"
                  disabled={!canReview || deciding}
                  onClick={() => handleDecision("APPROVED")}
                  className="inline-flex items-center gap-1.5 rounded-md bg-teal-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-800 disabled:opacity-50"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Approve (Simulated)
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
