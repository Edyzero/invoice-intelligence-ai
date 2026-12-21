import type {
  DashboardMetrics,
  DocumentDetail,
  EvaluationReport,
  ExtractedInvoiceData,
  PaginatedAudit,
  PaginatedDocuments,
  ProviderStatus,
  SampleDocument,
} from "../types/api";

export type PilotSession = { actor: string | null; role: "viewer" | "reviewer" | "operator" | "admin" };

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

export function apiUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE}${path}`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(apiUrl(path), init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      // Keep the HTTP status when the response is empty or is not JSON.
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
  getSession: () => requestJson<PilotSession>("/api/v1/session"),
  stageErp: (doc: DocumentDetail) =>
    requestJson<{ receipt: string }>(`/api/v1/documents/${encodeURIComponent(doc.id)}/stage-erp?revision=${doc.revision}`, {
      method: "POST",
    }),
  getHealth: () => requestJson<any>("/api/v1/health"),
  getProviders: () => requestJson<ProviderStatus[]>("/api/v1/providers"),
  getDashboard: () => requestJson<DashboardMetrics>("/api/v1/dashboard"),
  getSamples: () => requestJson<{ count: number; samples: SampleDocument[] }>("/api/v1/samples"),

  processSample: (sampleId: string, provider: string) =>
    requestJson<DocumentDetail>(
      `/api/v1/samples/${encodeURIComponent(sampleId)}/process?provider=${encodeURIComponent(provider)}`,
      { method: "POST" }
    ),

  uploadDocuments: async (files: File[], provider: string) => {
    const documents: DocumentDetail[] = [];
    const errors: Array<{ filename: string; error: string }> = [];
    if (files.length > 20) throw new Error("Select up to 20 files per batch.");
    for (const file of files) {
      const body = new FormData();
      body.append("file", file);
      body.append("provider", provider);
      try {
        const job = await requestJson<{ id: string }>("/api/v1/jobs", { method: "POST", body });
        const until = Date.now() + 10 * 60 * 1000;
        for (;;) {
          await new Promise((resolve) => setTimeout(resolve, 1200));
          const state = await requestJson<{ status: string; document_id: string | null; error: string | null }>(
            `/api/v1/jobs/${job.id}`
          );
          if (state.status === "FAILED") throw new Error(state.error || "Invoice processing failed.");
          if (state.status === "DONE" && state.document_id) {
            documents.push(await requestJson<DocumentDetail>(`/api/v1/documents/${state.document_id}`));
            break;
          }
          if (Date.now() > until) throw new Error(`Job ${job.id} is still processing. Check the queue before retrying.`);
        }
      } catch (err) {
        errors.push({ filename: file.name, error: err instanceof Error ? err.message : "Upload failed." });
      }
    }
    return { documents, errors, processed_count: documents.length, error_count: errors.length };
  },

  listDocuments: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") {
        qs.set(k, String(v));
      }
    });
    return requestJson<PaginatedDocuments>(`/api/v1/documents?${qs.toString()}`);
  },

  getDocument: (id: string) => requestJson<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(id)}`),

  updateFields: (
    id: string,
    payload: { reviewer_name: string; notes?: string; extracted_data: ExtractedInvoiceData }
  ) =>
    requestJson<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(id)}/fields`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  submitReview: (
    id: string,
    payload: { action: "APPROVED" | "REJECTED"; reviewer_name: string; notes?: string }
  ) =>
    requestJson<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(id)}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  reprocessDocument: (id: string, provider: string) =>
    requestJson<DocumentDetail>(`/api/v1/documents/${encodeURIComponent(id)}/reprocess`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider }),
    }),

  listAudit: (params: Record<string, string | number | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== "ALL") {
        qs.set(k, String(v));
      }
    });
    return requestJson<PaginatedAudit>(`/api/v1/audit?${qs.toString()}`);
  },

  getEvaluation: () => requestJson<EvaluationReport>("/api/v1/evaluation"),

  exportUrl: (format: "csv" | "json", status = "ALL") =>
    apiUrl(`/api/v1/exports/${format}?status=${encodeURIComponent(status)}`),
};
