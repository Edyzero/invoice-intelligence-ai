"""Pydantic v2 schemas for schema-constrained AI extraction, validation, and REST APIs."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalize_money_token(v: Any) -> str | None:
    if v is None or v == "":
        return None
    s = str(v).strip()
    if not s or s.lower() in {"null", "none", "n/a", "unknown"}:
        return None
    # Strip currency symbols/codes and thousand separators while preserving decimal digits
    cleaned = re.sub(r"^(?:USD|EUR|GBP|CAD|AUD|CHF|JPY|\$|€|£)\s*", "", s, flags=re.IGNORECASE)
    cleaned = cleaned.replace("$", "").replace(",", "").strip()
    if cleaned.startswith("-") and cleaned[1:].replace(".", "", 1).isdigit():
        # Discounts may be printed as -$78.91; keep positive numeric string unless negative total
        return cleaned
    return cleaned or None


class LineItemExtracted(BaseModel):
    """Single invoice line item proposed by an extraction provider."""

    description: str | None = Field(default=None, description="Item or service description verbatim from invoice")
    quantity: str | None = Field(default=None, description="Numeric quantity as string, or null if missing")
    unit_price: str | None = Field(default=None, description="Numeric unit price without currency symbol, or null")
    line_total: str | None = Field(default=None, description="Numeric line total without currency symbol, or null")

    @field_validator("quantity", mode="before")
    @classmethod
    def _coerce_qty_str(cls, v: Any) -> str | None:
        if v is None or v == "":
            return None
        s = str(v).strip()
        if s.lower() in {"null", "none", "n/a"}:
            return None
        return s

    @field_validator("unit_price", "line_total", mode="before")
    @classmethod
    def _coerce_numeric_str(cls, v: Any) -> str | None:
        return _normalize_money_token(v)


class ExtractedInvoiceSchema(BaseModel):
    """Schema-constrained structured invoice payload returned by extraction providers.

    All fields are nullable; providers MUST return null for missing or unsupported
    values and NEVER invent missing information.
    """

    invoice_number: str | None = Field(default=None, description="Invoice identifier or number, or null if absent")
    vendor_name: str | None = Field(default=None, description="Supplier/vendor legal name, or null if absent")
    vendor_id: str | None = Field(default=None, description="Vendor code/identifier if shown, else null")
    invoice_date: str | None = Field(default=None, description="Invoice issue date in YYYY-MM-DD format if present")
    due_date: str | None = Field(default=None, description="Payment due date in YYYY-MM-DD format if present")
    po_number: str | None = Field(default=None, description="Purchase order number (e.g., PO-2026-0001), or null")
    currency: str | None = Field(default=None, description="3-letter ISO-4217 currency code (USD, EUR, GBP, CAD)")
    subtotal: str | None = Field(default=None, description="Numeric subtotal without currency symbols, or null")
    tax: str | None = Field(default=None, description="Numeric tax/VAT amount without currency symbols, or null")
    discounts: str | None = Field(default=None, description="Numeric discount amount (positive number) or null")
    total: str | None = Field(default=None, description="Numeric invoice grand total without currency symbols, or null")
    line_items: list[LineItemExtracted] = Field(default_factory=list, description="Extracted line items")

    @field_validator("subtotal", "tax", "total", mode="before")
    @classmethod
    def _coerce_money(cls, v: Any) -> str | None:
        return _normalize_money_token(v)

    @field_validator("discounts", mode="before")
    @classmethod
    def _coerce_discount(cls, v: Any) -> str | None:
        val = _normalize_money_token(v)
        if val and val.startswith("-"):
            val = val.lstrip("-")
        return val

    @field_validator("invoice_number", "vendor_name", "vendor_id", "invoice_date", "due_date", "po_number", "currency", mode="before")
    @classmethod
    def _blank_to_none(cls, v: Any) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        if not s or s.lower() in {"null", "none", "n/a", "unknown"}:
            return None
        return s


class FieldEvidence(BaseModel):
    """Document grounding evidence linking an extracted field to a source page and bounding box."""

    field: str
    value: str | None = None
    page_number: int = 1
    source_text: str | None = None
    bbox: list[float] | None = Field(
        default=None,
        description="Normalized [x0, y0, x1, y1] coordinates in 0..1 range on the rendered page image",
    )
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class ValidationExceptionItem(BaseModel):
    """Single deterministic validation discrepancy or risk finding."""

    code: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    field: str | None = None
    message: str
    expected: str | None = None
    actual: str | None = None


class POLineComparison(BaseModel):
    """Side-by-side comparison of an invoice line item against a matched PO line."""

    description: str
    po_quantity: str | None = None
    invoice_quantity: str | None = None
    po_unit_price: str | None = None
    invoice_unit_price: str | None = None
    po_line_total: str | None = None
    invoice_line_total: str | None = None
    status: Literal["MATCH", "QTY_MISMATCH", "PRICE_MISMATCH", "UNMATCHED_INVOICE_LINE", "MISSING_ON_INVOICE"]


class POMatchResult(BaseModel):
    """Deterministic purchase-order reconciliation result."""

    matched: bool = False
    po_number: str | None = None
    po_vendor_code: str | None = None
    po_vendor_name: str | None = None
    po_currency: str | None = None
    po_subtotal: str | None = None
    po_tax: str | None = None
    po_total: str | None = None
    po_status: str | None = None
    line_comparisons: list[POLineComparison] = Field(default_factory=list)
    summary: str = ""


class DuplicateMatch(BaseModel):
    """Detected exact or semantic duplicate invoice reference."""

    matched_document_id: str
    matched_filename: str
    matched_invoice_number: str | None = None
    match_type: Literal["EXACT_SHA256", "SEMANTIC_VENDOR_INVOICE", "SEMANTIC_VENDOR_AMOUNT_DATE"]
    similarity_note: str


class ValidationResultSchema(BaseModel):
    """Aggregate deterministic validation output."""

    is_valid: bool
    highest_severity: Literal["NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    recommended_action: Literal["READY_FOR_APPROVAL", "NEEDS_HUMAN_REVIEW", "REJECT_RECOMMENDED"]
    exceptions: list[ValidationExceptionItem] = Field(default_factory=list)
    po_match: POMatchResult = Field(default_factory=POMatchResult)
    duplicates: list[DuplicateMatch] = Field(default_factory=list)
    computed_subtotal: str | None = None
    computed_total: str | None = None
    prompt_injection_signals: list[str] = Field(default_factory=list)


class ProviderStatusResponse(BaseModel):
    name: str
    display_name: str
    mode: Literal["multimodal", "text_llm", "deterministic", "fixture"]
    model_identifier: str
    available: bool
    cloud_service: bool
    reason: str
    privacy_note: str


class DocumentPageResponse(BaseModel):
    page_number: int
    width: int
    height: int
    rotation_applied: int
    ocr_used: bool
    ocr_confidence: float | None = None
    image_url: str


class ReviewDecisionItem(BaseModel):
    id: str
    revision: int
    action: Literal["APPROVED", "REJECTED", "CORRECTED"]
    reviewer_name: str
    notes: str | None = None
    corrections: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class DocumentListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    mime_type: str
    page_count: int
    status: str
    provider_used: str
    model_identifier: str
    invoice_number: str | None = None
    vendor_name: str | None = None
    po_number: str | None = None
    currency: str | None = None
    total: str | None = None
    highest_severity: str = "NONE"
    exception_count: int = 0
    exception_codes: list[str] = Field(default_factory=list)
    is_duplicate: bool = False
    processing_ms: int = 0
    revision: int = 1
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(BaseModel):
    id: str
    filename: str
    mime_type: str
    file_size_bytes: int
    page_count: int
    sha256: str
    status: str
    provider_used: str
    model_identifier: str
    workflow_thread_id: str | None = None
    processing_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    estimated_cost_usd: float | None = None
    ocr_used: bool
    ocr_confidence: float | None = None
    revision: int
    created_at: datetime
    updated_at: datetime
    pages: list[DocumentPageResponse]
    extracted_data: ExtractedInvoiceSchema
    raw_model_output: dict[str, Any]
    evidence: list[FieldEvidence]
    validation: ValidationResultSchema
    workflow_trace: list[dict[str, Any]]
    review_history: list[ReviewDecisionItem]


class FieldCorrectionRequest(BaseModel):
    reviewer_name: str = Field(default="Operations Reviewer", min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)
    extracted_data: ExtractedInvoiceSchema


class ReviewDecisionRequest(BaseModel):
    action: Literal["APPROVED", "REJECTED"]
    reviewer_name: str = Field(default="Operations Reviewer", min_length=1, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)


class ReprocessRequest(BaseModel):
    provider: Literal["deterministic", "ollama", "hybrid", "gemini", "fixture"] = "deterministic"


class AuditEventResponse(BaseModel):
    id: str
    document_id: str | None = None
    filename: str | None = None
    event_type: str
    actor: str
    provider_name: str | None = None
    model_identifier: str | None = None
    duration_ms: int | None = None
    revision: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
