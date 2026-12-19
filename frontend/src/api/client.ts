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
      // ignore json parse error
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export const api = {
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
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("provider", provider);
    return requestJson<{
      processed_count: number;
      error_count: number;
      documents: DocumentDetail[];
      errors: Array<{ filename: string; error: string }>;
    }>("/api/v1/documents/upload", {
      method: "POST",
      body: form,
    });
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
