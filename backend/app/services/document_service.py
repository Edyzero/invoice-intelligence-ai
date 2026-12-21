"""Transactional service layer for document processing, corrections, human review, and analytics."""

from __future__ import annotations

import time
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.db.models import (
    AuditEvent,
    Document,
    DocumentPage,
    Extraction,
    ReviewDecision,
    ValidationResult,
)
from app.pipeline.evidence import ground_extraction_evidence
from app.pipeline.ingestion import IngestedDocument, IngestedPage
from app.pipeline.validation import (
    assemble_validation_result,
    check_duplicate_invoices,
    match_purchase_order,
    parse_decimal,
    validate_invoice_fields,
)
from app.providers.base import ExtractionProvider
from app.providers.registry import resolve_provider
from app.schemas.invoice import (
    DocumentDetailResponse,
    DocumentListItem,
    DocumentPageResponse,
    ExtractedInvoiceSchema,
    FieldCorrectionRequest,
    FieldEvidence,
    ReviewDecisionItem,
    ReviewDecisionRequest,
    ValidationResultSchema,
)
from app.workflow.graph import run_invoice_workflow

logger = get_logger(__name__)


def _build_detail_response(doc: Document) -> DocumentDetailResponse:
    latest_ext = doc.extractions[-1] if doc.extractions else None
    latest_val = doc.validations[-1] if doc.validations else None

    extracted = (
        ExtractedInvoiceSchema.model_validate(latest_ext.extracted_data_json)
        if latest_ext
        else ExtractedInvoiceSchema()
    )
    evidence = (
        [FieldEvidence.model_validate(e) for e in latest_ext.evidence_json]
        if latest_ext
        else []
    )
    validation = (
        ValidationResultSchema.model_validate(latest_val.result_json)
        if latest_val
        else ValidationResultSchema(
            is_valid=False,
            highest_severity="HIGH",
            recommended_action="NEEDS_HUMAN_REVIEW",
        )
    )
    pages = [
        DocumentPageResponse(
            page_number=p.page_number,
            width=p.width,
            height=p.height,
            rotation_applied=p.rotation_applied,
            ocr_used=p.ocr_used,
            ocr_confidence=p.ocr_confidence,
            image_url=f"/api/v1/documents/{doc.id}/pages/{p.page_number}/image",
        )
        for p in doc.pages
    ]
    reviews = [
        ReviewDecisionItem(
            id=r.id,
            revision=r.revision,
            action=r.action,  # type: ignore[arg-type]
            reviewer_name=r.reviewer_name,
            notes=r.notes,
            corrections=r.corrections_json or {},
            created_at=r.created_at,
        )
        for r in doc.reviews
    ]

    return DocumentDetailResponse(
        id=doc.id,
        filename=doc.filename,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        page_count=doc.page_count,
        sha256=doc.sha256,
        status=doc.status,
        provider_used=doc.provider_used,
        model_identifier=doc.model_identifier,
        workflow_thread_id=doc.workflow_thread_id,
        processing_ms=doc.processing_ms,
        prompt_tokens=doc.prompt_tokens,
        completion_tokens=doc.completion_tokens,
        estimated_cost_usd=doc.estimated_cost_usd,
        ocr_used=doc.ocr_used,
        ocr_confidence=doc.ocr_confidence,
        revision=doc.revision,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        pages=pages,
        extracted_data=extracted,
        raw_model_output=latest_ext.raw_output_json if latest_ext else {},
        evidence=evidence,
        validation=validation,
        workflow_trace=list(doc.workflow_trace_json or []),
        review_history=reviews,
    )


def build_list_item(doc: Document) -> DocumentListItem:
    latest_val = doc.validations[-1] if doc.validations else None
    exc_codes: list[str] = []
    if latest_val and isinstance(latest_val.result_json, dict):
        exc_codes = [str(e.get("code")) for e in latest_val.result_json.get("exceptions", []) if e.get("code")]
    return DocumentListItem(
        id=doc.id,
        filename=doc.filename,
        mime_type=doc.mime_type,
        page_count=doc.page_count,
        status=doc.status,
        provider_used=doc.provider_used,
        model_identifier=doc.model_identifier,
        invoice_number=doc.invoice_number,
        vendor_name=doc.vendor_name,
        po_number=doc.po_number,
        currency=doc.currency,
        total=doc.total_amount,
        highest_severity=doc.highest_severity,
        exception_count=doc.exception_count,
        exception_codes=exc_codes,
        is_duplicate=doc.is_duplicate,
        processing_ms=doc.processing_ms,
        revision=doc.revision,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def process_uploaded_document(
    db: Session,
    content: bytes,
    filename: str,
    provider_name: str = "deterministic",
    idempotency_key: str | None = None,
    settings: Settings | None = None,
    provider_override: ExtractionProvider | None = None,
    use_sqlite_checkpoint: bool = True,
    actor: str = "system",
) -> DocumentDetailResponse:
    """Ingest, extract, validate, reconcile, and persist a newly uploaded invoice document."""
    cfg = settings or get_settings()

    # Fail early if the requested provider is unavailable. Do not substitute another provider.
    if provider_override is None:
        resolve_provider(provider_name, cfg)

    # Optional explicit idempotency key support for safe client retries
    if idempotency_key:
        existing_evt = db.scalar(
            select(AuditEvent).where(
                AuditEvent.event_type == "DOCUMENT_PROCESSED",
                AuditEvent.details_json["idempotency_key"].as_string() == idempotency_key,
            )
        )
        if existing_evt and existing_evt.document_id:
            existing_doc = db.get(Document, existing_evt.document_id)
            if existing_doc is not None:
                return _build_detail_response(existing_doc)

    doc_id = str(uuid.uuid4())
    t0 = time.perf_counter()

    final_state, ingested = run_invoice_workflow(
        document_id=doc_id,
        filename=filename,
        provider_name=provider_name,
        db=db,
        settings=cfg,
        raw_bytes=content,
        provider_override=provider_override,
        persist_files=True,
        use_sqlite_checkpoint=use_sqlite_checkpoint,
        timeout_s=cfg.ollama_timeout_seconds if provider_name in {"ollama", "hybrid"} else cfg.gemini_timeout_seconds,
    )
    total_ms = int((time.perf_counter() - t0) * 1000)

    if ingested is None:
        # Ingestion failed before files were stored (invalid magic bytes, oversized, too many pages)
        raise ValueError(final_state.get("error_message") or "Document ingestion failed.")

    extracted = ExtractedInvoiceSchema.model_validate(final_state.get("extracted_data") or {})
    validation = ValidationResultSchema.model_validate(
        final_state.get("validation_result")
        or {
            "is_valid": False,
            "highest_severity": "CRITICAL",
            "recommended_action": "NEEDS_HUMAN_REVIEW",
            "exceptions": [
                {
                    "code": "EXTRACTION_FAILED",
                    "severity": "CRITICAL",
                    "field": "document",
                    "message": final_state.get("error_message") or "Extraction failed after retries.",
                }
            ],
        }
    )

    is_dup = len(validation.duplicates) > 0 or any(
        e.code in {"EXACT_DUPLICATE", "SEMANTIC_DUPLICATE"} for e in validation.exceptions
    )

    doc = Document(
        id=doc_id,
        filename=ingested.filename,
        stored_path=str(ingested.stored_path) if ingested.stored_path else "",
        mime_type=ingested.mime_type,
        file_size_bytes=ingested.file_size_bytes,
        page_count=ingested.page_count,
        sha256=ingested.sha256,
        status=final_state.get("final_status", "NEEDS_HUMAN_REVIEW"),
        provider_used=provider_name,
        model_identifier=final_state.get("model_identifier") or provider_name,
        workflow_thread_id=doc_id,
        invoice_number=extracted.invoice_number,
        vendor_name=extracted.vendor_name,
        po_number=extracted.po_number,
        currency=extracted.currency,
        total_amount=extracted.total,
        highest_severity=validation.highest_severity,
        exception_count=len(validation.exceptions),
        is_duplicate=is_dup,
        processing_ms=total_ms,
        prompt_tokens=final_state.get("prompt_tokens"),
        completion_tokens=final_state.get("completion_tokens"),
        estimated_cost_usd=final_state.get("estimated_cost_usd"),
        ocr_used=ingested.ocr_used,
        ocr_confidence=ingested.avg_ocr_confidence,
        workflow_trace_json=list(final_state.get("trace") or []),
        revision=1,
    )
    db.add(doc)
    db.flush()

    for p in ingested.pages:
        db.add(
            DocumentPage(
                document_id=doc_id,
                page_number=p.page_number,
                image_path=str(p.image_path) if p.image_path else "",
                width=p.width,
                height=p.height,
                rotation_applied=p.rotation_applied,
                ocr_used=p.ocr_used,
                ocr_confidence=p.ocr_confidence,
                raw_text=p.raw_text,
                word_boxes_json=p.word_boxes,
            )
        )

    db.add(
        Extraction(
            document_id=doc_id,
            revision=1,
            provider_name=provider_name,
            model_identifier=doc.model_identifier,
            raw_output_json=final_state.get("raw_model_output") or {"error": final_state.get("error_message")},
            extracted_data_json=extracted.model_dump(),
            evidence_json=list(final_state.get("evidence") or []),
        )
    )
    db.add(
        ValidationResult(
            document_id=doc_id,
            revision=1,
            is_valid=validation.is_valid,
            highest_severity=validation.highest_severity,
            recommended_action=validation.recommended_action,
            result_json=validation.model_dump(),
        )
    )
    db.add(
        AuditEvent(
            document_id=doc_id,
            filename=doc.filename,
            event_type="DOCUMENT_PROCESSED",
            actor=actor,
            provider_name=provider_name,
            model_identifier=doc.model_identifier,
            duration_ms=total_ms,
            revision=1,
            details_json={
                "status": doc.status,
                "highest_severity": doc.highest_severity,
                "exception_codes": [e.code for e in validation.exceptions],
                "is_duplicate": is_dup,
                "ocr_used": ingested.ocr_used,
                **({"idempotency_key": idempotency_key} if idempotency_key else {}),
            },
        )
    )
    db.commit()
    db.refresh(doc)
    logger.info(
        "Document processed",
        extra={"structured": {"document_id": doc_id, "provider": provider_name, "status": doc.status, "ms": total_ms}},
    )
    return _build_detail_response(doc)


def apply_field_corrections(
    db: Session,
    document_id: str,
    req: FieldCorrectionRequest,
    settings: Settings | None = None,
) -> DocumentDetailResponse:
    """Save human edits as a new revision and re-run deterministic validation & PO matching."""
    cfg = settings or get_settings()
    doc = db.get(Document, document_id)
    if doc is None:
        raise LookupError(f"Document {document_id} not found.")

    latest_ext = doc.extractions[-1] if doc.extractions else None
    prior_data = latest_ext.extracted_data_json if latest_ext else {}
    new_data = req.extracted_data.model_dump()

    # Compute concise field diff for audit trail
    diff: dict[str, dict[str, Any]] = {}
    for k, new_val in new_data.items():
        old_val = prior_data.get(k)
        if old_val != new_val:
            diff[k] = {"before": old_val, "after": new_val}

    next_rev = doc.revision + 1
    t0 = time.perf_counter()

    # Reconstruct lightweight IngestedDocument for re-grounding evidence boxes
    reconstructed_pages = [
        IngestedPage(
            page_number=p.page_number,
            image_path=Path(p.image_path) if p.image_path else None,
            width=p.width,
            height=p.height,
            rotation_applied=p.rotation_applied,
            ocr_used=p.ocr_used,
            ocr_confidence=p.ocr_confidence,
            raw_text=p.raw_text,
            word_boxes=list(p.word_boxes_json or []),
        )
        for p in doc.pages
    ]
    reconstructed = IngestedDocument(
        document_id=doc.id,
        filename=doc.filename,
        stored_path=Path(doc.stored_path) if doc.stored_path else None,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        sha256=doc.sha256,
        page_count=doc.page_count,
        raw_bytes=b"",
        pages=reconstructed_pages,
    )
    evidence = ground_extraction_evidence(req.extracted_data, reconstructed)

    # Re-run deterministic Stage 3 validation on human-corrected values
    field_exc, comp_sub, comp_tot, inj_signals = validate_invoice_fields(
        extracted=req.extracted_data,
        raw_document_text=reconstructed.full_text,
        db=db,
        settings=cfg,
        ocr_confidence=None,  # The original OCR confidence does not describe edited values.
    )
    po_match, po_exc = match_purchase_order(extracted=req.extracted_data, db=db, settings=cfg)
    dups, dup_exc = check_duplicate_invoices(
        current_document_id=doc.id,
        sha256=doc.sha256,
        extracted=req.extracted_data,
        db=db,
    )
    validation = assemble_validation_result(
        field_exceptions=field_exc,
        po_match=po_match,
        po_exceptions=po_exc,
        duplicates=dups,
        dup_exceptions=dup_exc,
        computed_subtotal=comp_sub,
        computed_total=comp_tot,
        injection_signals=inj_signals,
    )

    duration_ms = int((time.perf_counter() - t0) * 1000)

    doc.revision = next_rev
    doc.invoice_number = req.extracted_data.invoice_number
    doc.vendor_name = req.extracted_data.vendor_name
    doc.po_number = req.extracted_data.po_number
    doc.currency = req.extracted_data.currency
    doc.total_amount = req.extracted_data.total
    doc.highest_severity = validation.highest_severity
    doc.exception_count = len(validation.exceptions)
    doc.is_duplicate = len(validation.duplicates) > 0
    doc.status = "READY_FOR_APPROVAL" if validation.recommended_action == "READY_FOR_APPROVAL" else "NEEDS_HUMAN_REVIEW"
    doc.updated_at = datetime.now(UTC)

    db.add(
        Extraction(
            document_id=doc.id,
            revision=next_rev,
            provider_name=doc.provider_used,
            model_identifier=f"{doc.model_identifier} (human-corrected)",
            raw_output_json=latest_ext.raw_output_json if latest_ext else {},
            extracted_data_json=new_data,
            evidence_json=[e.model_dump() for e in evidence],
        )
    )
    db.add(
        ValidationResult(
            document_id=doc.id,
            revision=next_rev,
            is_valid=validation.is_valid,
            highest_severity=validation.highest_severity,
            recommended_action=validation.recommended_action,
            result_json=validation.model_dump(),
        )
    )
    db.add(
        ReviewDecision(
            document_id=doc.id,
            revision=next_rev,
            action="CORRECTED",
            reviewer_name=req.reviewer_name,
            notes=req.notes,
            corrections_json=diff,
        )
    )
    db.add(
        AuditEvent(
            document_id=doc.id,
            filename=doc.filename,
            event_type="FIELDS_CORRECTED",
            actor=req.reviewer_name,
            provider_name=doc.provider_used,
            model_identifier=doc.model_identifier,
            duration_ms=duration_ms,
            revision=next_rev,
            details_json={
                "changed_fields": list(diff.keys()),
                "diff": diff,
                "remaining_exceptions": [e.code for e in validation.exceptions],
                "new_status": doc.status,
            },
        )
    )
    db.commit()
    db.refresh(doc)
    return _build_detail_response(doc)


def record_review_decision(
    db: Session,
    document_id: str,
    req: ReviewDecisionRequest,
) -> DocumentDetailResponse:
    """Record explicit human approval or rejection of simulated invoice processing."""
    doc = db.get(Document, document_id)
    if doc is None:
        raise LookupError(f"Document {document_id} not found.")

    doc.status = req.action  # APPROVED or REJECTED
    doc.updated_at = datetime.now(UTC)

    db.add(
        ReviewDecision(
            document_id=doc.id,
            revision=doc.revision,
            action=req.action,
            reviewer_name=req.reviewer_name,
            notes=req.notes,
            corrections_json={},
        )
    )
    db.add(
        AuditEvent(
            document_id=doc.id,
            filename=doc.filename,
            event_type=f"REVIEW_{req.action}",
            actor=req.reviewer_name,
            provider_name=doc.provider_used,
            model_identifier=doc.model_identifier,
            duration_ms=0,
            revision=doc.revision,
            details_json={
                "action": req.action,
                "notes": req.notes,
                "simulated_only": True,
                "highest_severity": doc.highest_severity,
                "exception_count": doc.exception_count,
            },
        )
    )
    db.commit()
    db.refresh(doc)
    return _build_detail_response(doc)


def reprocess_document(
    db: Session,
    document_id: str,
    provider_name: str,
    settings: Settings | None = None,
    actor: str = "user",
) -> DocumentDetailResponse:
    """Re-run extraction and validation on an existing stored document using a chosen provider."""
    cfg = settings or get_settings()
    doc = db.get(Document, document_id)
    if doc is None:
        raise LookupError(f"Document {document_id} not found.")

    resolve_provider(provider_name, cfg)
    stored = Path(doc.stored_path)
    if not stored.exists():
        raise FileNotFoundError("Original stored document file is no longer available on disk.")

    raw_bytes = stored.read_bytes()
    reconstructed_pages = [
        IngestedPage(
            page_number=p.page_number,
            image_path=Path(p.image_path) if p.image_path else None,
            width=p.width,
            height=p.height,
            rotation_applied=p.rotation_applied,
            ocr_used=p.ocr_used,
            ocr_confidence=p.ocr_confidence,
            raw_text=p.raw_text,
            word_boxes=list(p.word_boxes_json or []),
        )
        for p in doc.pages
    ]
    pre_ingested = IngestedDocument(
        document_id=doc.id,
        filename=doc.filename,
        stored_path=stored,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        sha256=doc.sha256,
        page_count=doc.page_count,
        raw_bytes=raw_bytes,
        pages=reconstructed_pages,
    )

    t0 = time.perf_counter()
    final_state, _ = run_invoice_workflow(
        document_id=doc.id,
        filename=doc.filename,
        provider_name=provider_name,
        db=db,
        settings=cfg,
        pre_ingested=pre_ingested,
        persist_files=False,
        timeout_s=cfg.ollama_timeout_seconds if provider_name in {"ollama", "hybrid"} else cfg.gemini_timeout_seconds,
    )
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    extracted = ExtractedInvoiceSchema.model_validate(final_state.get("extracted_data") or {})
    validation = ValidationResultSchema.model_validate(
        final_state.get("validation_result")
        or {
            "is_valid": False,
            "highest_severity": "CRITICAL",
            "recommended_action": "NEEDS_HUMAN_REVIEW",
            "exceptions": [
                {
                    "code": "EXTRACTION_FAILED",
                    "severity": "CRITICAL",
                    "field": "document",
                    "message": final_state.get("error_message") or "Reprocessing failed.",
                }
            ],
        }
    )

    next_rev = doc.revision + 1
    doc.revision = next_rev
    doc.provider_used = provider_name
    doc.model_identifier = final_state.get("model_identifier") or provider_name
    doc.status = final_state.get("final_status", "NEEDS_HUMAN_REVIEW")
    doc.invoice_number = extracted.invoice_number
    doc.vendor_name = extracted.vendor_name
    doc.po_number = extracted.po_number
    doc.currency = extracted.currency
    doc.total_amount = extracted.total
    doc.highest_severity = validation.highest_severity
    doc.exception_count = len(validation.exceptions)
    doc.is_duplicate = len(validation.duplicates) > 0
    doc.processing_ms = elapsed_ms
    doc.prompt_tokens = final_state.get("prompt_tokens")
    doc.completion_tokens = final_state.get("completion_tokens")
    doc.estimated_cost_usd = final_state.get("estimated_cost_usd")
    doc.workflow_trace_json = list(final_state.get("trace") or [])
    doc.updated_at = datetime.now(UTC)

    db.add(
        Extraction(
            document_id=doc.id,
            revision=next_rev,
            provider_name=provider_name,
            model_identifier=doc.model_identifier,
            raw_output_json=final_state.get("raw_model_output") or {},
            extracted_data_json=extracted.model_dump(),
            evidence_json=list(final_state.get("evidence") or []),
        )
    )
    db.add(
        ValidationResult(
            document_id=doc.id,
            revision=next_rev,
            is_valid=validation.is_valid,
            highest_severity=validation.highest_severity,
            recommended_action=validation.recommended_action,
            result_json=validation.model_dump(),
        )
    )
    db.add(
        AuditEvent(
            document_id=doc.id,
            filename=doc.filename,
            event_type="DOCUMENT_REPROCESSED",
            actor=actor,
            provider_name=provider_name,
            model_identifier=doc.model_identifier,
            duration_ms=elapsed_ms,
            revision=next_rev,
            details_json={"status": doc.status, "exception_count": doc.exception_count},
        )
    )
    db.commit()
    db.refresh(doc)
    return _build_detail_response(doc)


def compute_dashboard_metrics(db: Session) -> dict[str, Any]:
    """Dynamically compute all operational dashboard metrics strictly from database records."""
    docs = db.scalars(select(Document).order_by(Document.created_at)).all()
    total_docs = len(docs)

    value_by_currency: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    status_counts: Counter[str] = Counter()
    exception_dist: Counter[str] = Counter()
    provider_usage: dict[str, dict[str, Any]] = {}
    daily_activity: dict[str, dict[str, int]] = defaultdict(lambda: {"processed": 0, "exceptions": 0, "approved": 0})
    latencies: list[int] = []

    succeeded_count = 0
    needs_review_count = 0
    duplicate_count = 0

    for d in docs:
        status_counts[d.status] += 1
        if d.status != "FAILED":
            succeeded_count += 1
        if d.status == "NEEDS_HUMAN_REVIEW":
            needs_review_count += 1
        if d.is_duplicate:
            duplicate_count += 1

        latencies.append(d.processing_ms)

        amt = parse_decimal(d.total_amount)
        if amt is not None:
            curr = (d.currency or "UNKNOWN").upper()
            value_by_currency[curr] += amt

        day_key = d.created_at.strftime("%Y-%m-%d")
        daily_activity[day_key]["processed"] += 1
        if d.exception_count > 0:
            daily_activity[day_key]["exceptions"] += 1
        if d.status == "APPROVED":
            daily_activity[day_key]["approved"] += 1

        # Exception distribution from latest validation
        if d.validations:
            res = d.validations[-1].result_json or {}
            for exc in res.get("exceptions", []):
                code = exc.get("code")
                if code:
                    exception_dist[code] += 1

        # Provider usage aggregation
        pkey = f"{d.provider_used}:{d.model_identifier}"
        if pkey not in provider_usage:
            provider_usage[pkey] = {
                "provider": d.provider_used,
                "model_identifier": d.model_identifier,
                "documents": 0,
                "total_ms": 0,
                "total_tokens": 0,
            }
        provider_usage[pkey]["documents"] += 1
        provider_usage[pkey]["total_ms"] += d.processing_ms
        provider_usage[pkey]["total_tokens"] += (d.prompt_tokens or 0) + (d.completion_tokens or 0)

    model_usage_list = [
        {
            "provider": v["provider"],
            "model_identifier": v["model_identifier"],
            "documents": v["documents"],
            "avg_latency_ms": round(v["total_ms"] / v["documents"], 1) if v["documents"] else 0.0,
            "total_tokens": v["total_tokens"],
        }
        for v in provider_usage.values()
    ]

    activity_series = [
        {"date": k, **v} for k, v in sorted(daily_activity.items())
    ]

    return {
        "total_documents": total_docs,
        "total_value_by_currency": [
            {"currency": curr, "total": str(val.quantize(Decimal("0.01")))}
            for curr, val in sorted(value_by_currency.items())
        ],
        "processing_success_rate": round((succeeded_count / total_docs) * 100.0, 1) if total_docs else 0.0,
        "documents_requiring_review": needs_review_count,
        "duplicate_detections": duplicate_count,
        "average_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0.0,
        "status_breakdown": dict(status_counts),
        "exception_distribution": [
            {"code": code, "count": count} for code, count in exception_dist.most_common()
        ],
        "model_usage": model_usage_list,
        "processing_activity": activity_series,
    }
