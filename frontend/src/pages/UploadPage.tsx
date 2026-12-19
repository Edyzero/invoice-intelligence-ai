import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import clsx from "clsx";
import {
  CheckCircle2,
  FileImage,
  FileText,
  Loader2,
  Play,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { api, type PilotSession } from "../api/client";
import { StatusBadge } from "../components/StatusBadge";
import type { DocumentDetail, ProviderStatus, SampleDocument } from "../types/api";

export function UploadPage() {
  const navigate = useNavigate();
  const { role } = useOutletContext<PilotSession>();
  const canProcess = ["admin", "operator"].includes(role);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<string>("deterministic");
  const [samples, setSamples] = useState<SampleDocument[]>([]);
  const [queuedFiles, setQueuedFiles] = useState<File[]>([]);
  const [isDragging, setIsDragging] = useState(false);

  const [processing, setProcessing] = useState(false);
  const [processingSampleId, setProcessingSampleId] = useState<string | null>(null);
  const [progressText, setProgressText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<DocumentDetail[]>([]);

  useEffect(() => {
    Promise.all([api.getProviders(), api.getSamples()])
      .then(([provs, sampleRes]) => {
        setProviders(provs.filter((p) => p.name !== "fixture"));
        setSamples(sampleRes.samples || []);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to initialize upload page."));
  }, []);

  const addFiles = (incoming: FileList | File[]) => {
    const valid = Array.from(incoming).filter((f) =>
      /\.(pdf|png|jpe?g)$/i.test(f.name)
    );
    if (valid.length < incoming.length) {
      setError("Some files were skipped. Only PDF, PNG, and JPEG invoices are supported.");
    } else {
      setError(null);
    }
    setQueuedFiles((prev) => [...prev, ...valid]);
  };

  const handleBatchUpload = async () => {
    if (queuedFiles.length === 0) return;
    setProcessing(true);
    setError(null);
    setProgressText(`Processing ${queuedFiles.length} document(s) via ${selectedProvider}...`);
    try {
      const resp = await api.uploadDocuments(queuedFiles, selectedProvider);
      setResults((prev) => [...resp.documents, ...prev]);
      setQueuedFiles([]);
      if (resp.errors.length > 0) {
        setError(resp.errors.map((e) => `${e.filename}: ${e.error}`).join(" | "));
      }
      setProgressText(`Processed ${resp.processed_count} document(s) successfully.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
      setProgressText(null);
    } finally {
      setProcessing(false);
    }
  };

  const handleRunSample = async (sample: SampleDocument, openImmediately = false) => {
    setProcessingSampleId(sample.sample_id);
    setError(null);
    try {
      const doc = await api.processSample(sample.sample_id, selectedProvider);
      setResults((prev) => [doc, ...prev]);
      if (openImmediately) {
        navigate(`/review/${doc.id}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sample processing failed.");
    } finally {
      setProcessingSampleId(null);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Document Upload</h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload digital PDFs, scanned PDFs, PNGs, or JPEGs for structured AI extraction and deterministic purchase-order reconciliation.
        </p>
      </div>

      {!canProcess && <p className="text-sm text-amber-800">You have read access to uploads. An operator can process invoices.</p>}
      {/* Provider Selector */}
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">1. Select Extraction Provider</h2>
        <p className="mt-0.5 text-xs text-slate-500">
          Cloud inference is never invoked silently. Choose an available local or explicitly configured provider.
        </p>
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          {providers.map((p) => {
            const selected = selectedProvider === p.name;
            return (
              <button
                key={p.name}
                type="button"
                disabled={!p.available}
                onClick={() => setSelectedProvider(p.name)}
                className={clsx(
                  "flex min-w-0 flex-col items-start rounded-lg border p-3.5 text-left transition-all",
                  selected
                    ? "border-blue-600 bg-blue-50/50 ring-1 ring-blue-600"
                    : "border-slate-200 bg-white hover:border-slate-300",
                  !p.available && "cursor-not-allowed opacity-60"
                )}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-slate-900">{p.display_name}</span>
                  <span
                    className={clsx(
                      "rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase",
                      p.available ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"
                    )}
                  >
                    {p.available ? "Ready" : "Offline"}
                  </span>
                </div>
                <span className="mt-1 break-all font-mono text-xs text-slate-600">{p.model_identifier}</span>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{p.privacy_note}</p>
                {!p.available && (
                  <p className="mt-1 text-[11px] font-medium text-amber-700">{p.reason}</p>
                )}
              </button>
            );
          })}
        </div>
      </section>

      {/* Drag & Drop Area */}
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">2. Upload Invoices (Single or Batch)</h2>
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            if (e.dataTransfer.files?.length) addFiles(e.dataTransfer.files);
          }}
          className={clsx(
            "mt-3 flex flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 text-center transition-colors",
            isDragging ? "border-blue-600 bg-blue-50/60" : "border-slate-300 bg-slate-50/50"
          )}
        >
          <UploadCloud className="h-9 w-9 text-slate-400" />
          <p className="mt-2 text-sm font-medium text-slate-700">
            Drag and drop PDF, PNG, or JPEG invoices here
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            Up to 20 files per batch · Max 15 MB per file · Magic-byte validated
          </p>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg"
            onChange={(e) => {
              if (e.target.files?.length) addFiles(e.target.files);
              e.target.value = "";
            }}
            className="hidden"
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="mt-3 rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Browse Files
          </button>
        </div>

        {/* Queued Files Preview */}
        {queuedFiles.length > 0 && (
          <div className="mt-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                Queued for Processing ({queuedFiles.length})
              </span>
              <button
                type="button"
                disabled={!canProcess || processing}
                onClick={handleBatchUpload}
                className="inline-flex items-center gap-2 rounded-md bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {processing ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <Play className="h-4 w-4" />
                    Process Batch ({queuedFiles.length})
                  </>
                )}
              </button>
            </div>

            <ul className="divide-y divide-slate-200 rounded-md border border-slate-200">
              {queuedFiles.map((file, idx) => (
                <li
                  key={`${file.name}-${idx}`}
                  className="flex items-center justify-between px-3 py-2 text-sm"
                >
                  <div className="flex items-center gap-2.5">
                    {file.type.startsWith("image/") ? (
                      <FileImage className="h-4 w-4 text-teal-600" />
                    ) : (
                      <FileText className="h-4 w-4 text-blue-600" />
                    )}
                    <span className="font-medium text-slate-800">{file.name}</span>
                    <span className="text-xs text-slate-500 tabular-nums">
                      {(file.size / 1024).toFixed(1)} KB
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => setQueuedFiles((prev) => prev.filter((_, i) => i !== idx))}
                    className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-rose-600"
                    aria-label={`Remove ${file.name}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {progressText && (
          <div className="mt-3 flex items-center gap-2 rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-800">
            {processing ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
            )}
            <span>{progressText}</span>
          </div>
        )}

        {error && (
          <div role="alert" className="mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">
            {error}
          </div>
        )}

        {/* Recent Processing Results */}
        {results.length > 0 && (
          <div className="mt-5">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
              Processed in This Session
            </h3>
            <div className="mt-2 divide-y divide-slate-200 rounded-md border border-slate-200">
              {results.map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5 text-sm"
                >
                  <div>
                    <div className="font-medium text-slate-900">{doc.filename}</div>
                    <div className="text-xs text-slate-500">
                      {doc.extracted_data.invoice_number || "No Invoice #"} ·{" "}
                      {doc.extracted_data.vendor_name || "Unknown Vendor"} ·{" "}
                      {doc.processing_ms} ms ({doc.provider_used})
                    </div>
                  </div>
                  <div className="flex items-center gap-2.5">
                    <StatusBadge status={doc.status} />
                    <Link
                      to={`/review/${doc.id}`}
                      className="rounded-md bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                    >
                      Inspect &amp; Review
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Built-in Sample Documents */}
      <section className="rounded-lg border border-slate-200 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              3. Built-In Synthetic Sample Documents ({samples.length})
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              One-click fictional test cases covering clean PDFs, arithmetic discrepancies, duplicates, scans, missing POs, and prompt-injection attempts.
            </p>
          </div>
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {samples.map((s) => {
            const busy = processingSampleId === s.sample_id;
            return (
              <div
                key={s.sample_id}
                className="flex flex-col justify-between rounded-lg border border-slate-200 bg-slate-50/40 p-3.5"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">{s.title}</h3>
                    <span className="shrink-0 rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[10px] text-slate-700">
                      {s.document_format}
                    </span>
                  </div>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">{s.filename}</p>
                  <div className="mt-2 flex flex-wrap gap-1">
                    <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-700">
                      {s.scenario}
                    </span>
                    {s.po_number && (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                        {s.po_number}
                      </span>
                    )}
                  </div>
                </div>

                <div className="mt-3 flex items-center gap-2 pt-2 border-t border-slate-200/70">
                  <button
                    type="button"
                    disabled={!canProcess || busy || processing}
                    onClick={() => handleRunSample(s, true)}
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-blue-700 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-blue-800 disabled:opacity-50"
                  >
                    {busy ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Play className="h-3.5 w-3.5" />
                    )}
                    <span>Process &amp; Review</span>
                  </button>
                  <button
                    type="button"
                    disabled={!canProcess || busy || processing}
                    onClick={() => handleRunSample(s, false)}
                    className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                  >
                    Queue
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
