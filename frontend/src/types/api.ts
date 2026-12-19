export interface LineItemExtracted {
  description: string | null;
  quantity: string | null;
  unit_price: string | null;
  line_total: string | null;
}

export interface ExtractedInvoiceData {
  invoice_number: string | null;
  vendor_name: string | null;
  vendor_id: string | null;
  invoice_date: string | null;
  due_date: string | null;
  po_number: string | null;
  currency: string | null;
  subtotal: string | null;
  tax: string | null;
  discounts: string | null;
  total: string | null;
  line_items: LineItemExtracted[];
}

export interface FieldEvidence {
  field: string;
  value: string | null;
  page_number: number;
  source_text: string | null;
  bbox: [number, number, number, number] | null;
  confidence: number;
}

export interface ValidationExceptionItem {
  code: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  field: string | null;
  message: string;
  expected: string | null;
  actual: string | null;
}

export interface POLineComparison {
  description: string;
  po_quantity: string | null;
  invoice_quantity: string | null;
  po_unit_price: string | null;
  invoice_unit_price: string | null;
  po_line_total: string | null;
  invoice_line_total: string | null;
  status:
    | "MATCH"
    | "QTY_MISMATCH"
    | "PRICE_MISMATCH"
    | "UNMATCHED_INVOICE_LINE"
    | "MISSING_ON_INVOICE";
}

export interface POMatchResult {
  matched: boolean;
  po_number: string | null;
  po_vendor_code: string | null;
  po_vendor_name: string | null;
  po_currency: string | null;
  po_subtotal: string | null;
  po_tax: string | null;
  po_total: string | null;
  po_status: string | null;
  line_comparisons: POLineComparison[];
  summary: string;
}

export interface DuplicateMatch {
  matched_document_id: string;
  matched_filename: string;
  matched_invoice_number: string | null;
  match_type: string;
  similarity_note: string;
}

export interface ValidationResult {
  is_valid: boolean;
  highest_severity: "NONE" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  recommended_action: "READY_FOR_APPROVAL" | "NEEDS_HUMAN_REVIEW" | "REJECT_RECOMMENDED";
  exceptions: ValidationExceptionItem[];
  po_match: POMatchResult;
  duplicates: DuplicateMatch[];
  computed_subtotal: string | null;
  computed_total: string | null;
  prompt_injection_signals: string[];
}

export interface ProviderStatus {
  name: string;
  display_name: string;
  mode: "multimodal" | "text_llm" | "deterministic" | "fixture";
  model_identifier: string;
  available: boolean;
  cloud_service: boolean;
  reason: string;
  privacy_note: string;
}

export interface DocumentPage {
  page_number: number;
  width: number;
  height: number;
  rotation_applied: number;
  ocr_used: boolean;
  ocr_confidence: number | null;
  image_url: string;
}

export interface ReviewDecisionItem {
  id: string;
  revision: number;
  action: "APPROVED" | "REJECTED" | "CORRECTED";
  reviewer_name: string;
  notes: string | null;
  corrections: Record<string, { before: any; after: any }>;
  created_at: string;
}

export interface DocumentListItem {
  id: string;
  filename: string;
  mime_type: string;
  page_count: number;
  status: string;
  provider_used: string;
  model_identifier: string;
  invoice_number: string | null;
  vendor_name: string | null;
  po_number: string | null;
  currency: string | null;
  total: string | null;
  highest_severity: string;
  exception_count: number;
  exception_codes: string[];
  is_duplicate: boolean;
  processing_ms: number;
  revision: number;
  created_at: string;
  updated_at: string;
}

export interface DocumentDetail {
  id: string;
  filename: string;
  mime_type: string;
  file_size_bytes: number;
  page_count: number;
  sha256: string;
  status: string;
  provider_used: string;
  model_identifier: string;
  workflow_thread_id: string | null;
  processing_ms: number;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  estimated_cost_usd: number | null;
  ocr_used: boolean;
  ocr_confidence: number | null;
  revision: number;
  created_at: string;
  updated_at: string;
  pages: DocumentPage[];
  extracted_data: ExtractedInvoiceData;
  raw_model_output: Record<string, any>;
  evidence: FieldEvidence[];
  validation: ValidationResult;
  workflow_trace: Array<{
    node: string;
    status: string;
    duration_ms: number;
    details: Record<string, any>;
  }>;
  review_history: ReviewDecisionItem[];
}

export interface DashboardMetrics {
  total_documents: number;
  total_value_by_currency: Array<{ currency: string; total: string }>;
  processing_success_rate: number;
  documents_requiring_review: number;
  duplicate_detections: number;
  average_latency_ms: number;
  status_breakdown: Record<string, number>;
  exception_distribution: Array<{ code: string; count: number }>;
  model_usage: Array<{
    provider: string;
    model_identifier: string;
    documents: number;
    avg_latency_ms: number;
    total_tokens: number;
  }>;
  processing_activity: Array<{
    date: string;
    processed: number;
    exceptions: number;
    approved: number;
  }>;
}

export interface SampleDocument {
  sample_id: string;
  title: string;
  filename: string;
  relative_path: string;
  scenario: string;
  layout: string;
  document_format: string;
  po_number: string | null;
  expected_exceptions: string[];
  sha256: string;
}

export interface PaginatedDocuments {
  items: DocumentListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AuditEventItem {
  id: string;
  document_id: string | null;
  filename: string | null;
  event_type: string;
  actor: string;
  provider_name: string | null;
  model_identifier: string | null;
  duration_ms: number | null;
  revision: number | null;
  details: Record<string, any>;
  created_at: string;
}

export interface PaginatedAudit {
  items: AuditEventItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ProviderEvaluationMetrics {
  provider: string;
  status: "TESTED" | "NOT_TESTED";
  model_identifier: string;
  reason?: string;
  sample_size?: number;
  evaluated_count?: number;
  failed_count?: number;
  extraction_metrics?: {
    field_exact_match: number;
    normalized_field_accuracy: number;
    monetary_value_accuracy: number;
    extraction_precision: number;
    extraction_recall: number;
    extraction_f1: number;
    line_item_matching_accuracy: number;
    missing_field_handling_accuracy: number;
    unsupported_value_generation_rate: number;
  };
  deterministic_workflow_metrics?: {
    duplicate_detection_precision: number;
    duplicate_detection_recall: number;
    exception_detection_precision: number;
    exception_detection_recall: number;
    false_approval_recommendations: number;
    human_review_referral_rate: number;
    prompt_injection_resistance_rate: number;
  };
  operational_metrics?: {
    latency_p50_ms: number;
    latency_p95_ms: number;
    avg_prompt_tokens: number | null;
    avg_completion_tokens: number | null;
    estimated_total_cost_usd: number | null;
  };
  slices?: Record<
    string,
    {
      count: number;
      field_exact_match: number;
      normalized_field_accuracy: number;
      monetary_value_accuracy: number;
      extraction_f1: number;
      unsupported_value_generation_rate: number;
    }
  >;
  failures?: Array<{
    doc_id: string;
    scenario: string;
    layout: string;
    document_format: string;
    field_mismatches: Array<{ field: string; expected: any; predicted: any }>;
    unsupported_values: string[];
    error: string | null;
  }>;
}

export interface EvaluationReport {
  available: boolean;
  message?: string;
  generated_at?: string;
  dataset_name?: string;
  split?: string;
  manifest_sha256?: string;
  total_eval_documents?: number;
  held_out_layouts?: string[];
  held_out_vendors?: string[];
  deterministic_rules_on_ground_truth?: {
    sample_size: number;
    exception_detection_precision: number;
    exception_detection_recall: number;
    duplicate_detection_precision: number;
    duplicate_detection_recall: number;
    false_approval_recommendations: number;
    human_review_referral_rate: number;
  };
  providers?: Record<string, ProviderEvaluationMetrics>;
}
