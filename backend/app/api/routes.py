"""FastAPI v1 endpoints for document ingestion, review, analytics, exports, audit, and evaluation."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    detect_verified_mime_type,
    safe_resolve_under,
    sanitize_csv_cell,
    sanitize_filename,
)
from app.db.models import (
    AuditEvent,
    Document,
    DocumentPage,
    PurchaseOrder,
    UploadJob,
    Vendor,
)
from app.db.session import get_db
from app.providers.base import ProviderUnavailableError
from app.providers.registry import list_provider_statuses
from app.schemas.invoice import (
    AuditEventResponse,
    DocumentDetailResponse,
    FieldCorrectionRequest,
    ProviderStatusResponse,
    ReprocessRequest,
    ReviewDecisionRequest,
)
from app.services.document_service import (
    _build_detail_response,
    apply_field_corrections,
    build_list_item,
    compute_dashboard_metrics,
    process_uploaded_document,
    record_review_decision,
    reprocess_document,
)
from app.services.erp import stage

router = APIRouter(prefix="/api/v1", tags=["invoice-intelligence"])

SEVERITY_ORDER = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


@router.get("/health")
def health_check(db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    vendor_count = db.scalar(select(func.count(Vendor.id))) or 0
    po_count = db.scalar(select(func.count(PurchaseOrder.id))) or 0
    doc_count = db.scalar(select(func.count(Document.id))) or 0
    providers = [p.model_dump() for p in list_provider_statuses(settings)]
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "environment": settings.app_env,
        "database": "connected",
        "seeded_vendors": vendor_count,
        "seeded_purchase_orders": po_count,
        "processed_documents": doc_count,
        "providers": providers,
    }


@router.get("/providers", response_model=list[ProviderStatusResponse])
def get_providers(settings: Settings = Depends(get_settings)) -> list[ProviderStatusResponse]:
    return list_provider_statuses(settings)


@router.get("/dashboard")
def get_dashboard(db: Session = Depends(get_db)) -> dict[str, Any]:
    return compute_dashboard_metrics(db)


@router.get("/samples")
def list_samples(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    manifest_file = settings.repo_root / "data" / "samples" / "sample_manifest.json"
    if not manifest_file.exists():
        return {"count": 0, "samples": []}
    data = json.loads(manifest_file.read_text(encoding="utf-8"))
    return data


@router.post("/samples/{sample_id}/process", response_model=DocumentDetailResponse)
def process_sample(
    request: Request,
    sample_id: str,
    provider: str = Query(default="deterministic"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentDetailResponse:
    manifest_file = settings.repo_root / "data" / "samples" / "sample_manifest.json"
    if not manifest_file.exists():
        raise HTTPException(status_code=404, detail="Sample manifest not found.")
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    match = next((s for s in manifest.get("samples", []) if s["sample_id"] == sample_id), None)
    if match is None:
        raise HTTPException(status_code=404, detail=f"Sample '{sample_id}' not found.")

    samples_root = settings.repo_root / "data" / "samples"
    file_path = safe_resolve_under(samples_root, settings.repo_root / match["relative_path"])
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Sample file missing on disk.")

    try:
        return process_uploaded_document(
            db=db,
            content=file_path.read_bytes(),
            actor=request.state.actor or "system",
            filename=match["filename"],
            provider_name=provider,
            settings=settings,
        )
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/documents/upload")
async def upload_documents(
    request: Request,
    files: list[UploadFile] = File(...),
    provider: str = Form(default="deterministic"),
    x_idempotency_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="At least one file is required.")
    if len(files) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 files per batch upload.")

    results: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []

    for idx, f in enumerate(files):
        raw_bytes = await f.read()
        fname = f.filename or f"invoice_{idx + 1}.pdf"
        idem_key = f"{x_idempotency_key}:{idx}" if x_idempotency_key else None
        try:
            detail = process_uploaded_document(
                db=db,
                content=raw_bytes,
                actor=request.state.actor or "system",
                filename=fname,
                provider_name=provider,
                idempotency_key=idem_key,
                settings=settings,
            )
            results.append(detail.model_dump(mode="json"))
        except ProviderUnavailableError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ValueError as exc:
            errors.append({"filename": fname, "error": str(exc)})

    if not results and errors:
        raise HTTPException(status_code=422, detail=errors[0]["error"])

    return {
        "processed_count": len(results),
        "error_count": len(errors),
        "documents": results,
        "errors": errors,
    }


@router.get("/documents")
def list_documents(
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    exception_code: str | None = Query(default=None),
    provider: str | None = Query(default=None),
    currency: str | None = Query(default=None),
    only_exceptions: bool = Query(default=False),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(Document)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Document.filename.ilike(like),
                Document.invoice_number.ilike(like),
                Document.vendor_name.ilike(like),
                Document.po_number.ilike(like),
            )
        )
    if status:
        stmt = stmt.where(Document.status == status)
    if severity:
        stmt = stmt.where(Document.highest_severity == severity)
    if provider:
        stmt = stmt.where(Document.provider_used == provider)
    if currency:
        stmt = stmt.where(Document.currency == currency.upper())
    if only_exceptions:
        stmt = stmt.where(Document.exception_count > 0)

    sort_map = {
        "created_at": Document.created_at,
        "updated_at": Document.updated_at,
        "filename": Document.filename,
        "vendor_name": Document.vendor_name,
        "status": Document.status,
        "exception_count": Document.exception_count,
        "processing_ms": Document.processing_ms,
    }
    col = sort_map.get(sort_by, Document.created_at)
    order_expr = asc(col) if sort_dir.lower() == "asc" else desc(col)
    stmt = stmt.order_by(order_expr)

    all_docs = db.scalars(stmt).all()
    items = [build_list_item(d) for d in all_docs]

    if exception_code:
        items = [it for it in items if exception_code in it.exception_codes]

    if sort_by == "severity":
        rev = sort_dir.lower() != "asc"
        items.sort(key=lambda x: SEVERITY_ORDER.get(x.highest_severity, 0), reverse=rev)
    elif sort_by == "total":
        rev = sort_dir.lower() != "asc"
        items.sort(key=lambda x: float(x.total) if x.total else -1.0, reverse=rev)

    total = len(items)
    start = (page - 1) * page_size
    paged = items[start : start + page_size]
    total_pages = max(1, (total + page_size - 1) // page_size)

    return {
        "items": [it.model_dump(mode="json") for it in paged],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


@router.get("/documents/{document_id}", response_model=DocumentDetailResponse)
def get_document(document_id: str, db: Session = Depends(get_db)) -> DocumentDetailResponse:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _build_detail_response(doc)


@router.get("/documents/{document_id}/pages/{page_number}/image")
def get_document_page_image(
    document_id: str,
    page_number: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    page = db.scalar(
        select(DocumentPage).where(
            DocumentPage.document_id == document_id,
            DocumentPage.page_number == page_number,
        )
    )
    if page is None or not page.image_path:
        raise HTTPException(status_code=404, detail="Rendered page image not found.")
    try:
        resolved = safe_resolve_under(settings.storage_path, Path(page.image_path))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail="Access denied.") from exc
    if not resolved.exists():
        raise HTTPException(status_code=404, detail="Image file missing on disk.")
    return FileResponse(resolved, media_type="image/png")


@router.patch("/documents/{document_id}/fields", response_model=DocumentDetailResponse)
def update_document_fields(
    request: Request,
    document_id: str,
    payload: FieldCorrectionRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentDetailResponse:
    try:
        if request.state.actor:
            payload.reviewer_name = request.state.actor
        return apply_field_corrections(
            db=db, document_id=document_id, req=payload, settings=settings
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/documents/{document_id}/review", response_model=DocumentDetailResponse)
def submit_review_decision(
    request: Request,
    document_id: str,
    payload: ReviewDecisionRequest,
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    try:
        if request.state.actor:
            payload.reviewer_name = request.state.actor
        return record_review_decision(db=db, document_id=document_id, req=payload)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/documents/{document_id}/reprocess", response_model=DocumentDetailResponse)
def reprocess_existing_document(
    request: Request,
    document_id: str,
    payload: ReprocessRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentDetailResponse:
    try:
        return reprocess_document(
            db=db,
            document_id=document_id,
            provider_name=payload.provider,
            settings=settings,
            actor=request.state.actor or "user",
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ProviderUnavailableError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/purchase-orders")
def list_purchase_orders(
    search: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(PurchaseOrder).order_by(PurchaseOrder.po_number)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(PurchaseOrder.po_number.ilike(like), PurchaseOrder.vendor_name.ilike(like)))
    rows = db.scalars(stmt.limit(limit)).all()
    return [
        {
            "po_number": r.po_number,
            "vendor_code": r.vendor_code,
            "vendor_name": r.vendor_name,
            "currency": r.currency,
            "expected_tax_rate": r.expected_tax_rate,
            "subtotal": r.subtotal,
            "tax": r.tax,
            "total": r.total,
            "status": r.status,
            "issue_date": r.issue_date,
            "line_items": r.line_items_json,
        }
        for r in rows
    ]


@router.get("/audit")
def list_audit_events(
    document_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(AuditEvent).order_by(desc(AuditEvent.created_at))
    if document_id:
        stmt = stmt.where(AuditEvent.document_id == document_id)
    if event_type:
        stmt = stmt.where(AuditEvent.event_type == event_type)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(AuditEvent.filename.ilike(like), AuditEvent.actor.ilike(like), AuditEvent.event_type.ilike(like)))

    all_events = db.scalars(stmt).all()
    total = len(all_events)
    start = (page - 1) * page_size
    sliced = all_events[start : start + page_size]

    items = [
        AuditEventResponse(
            id=e.id,
            document_id=e.document_id,
            filename=e.filename,
            event_type=e.event_type,
            actor=e.actor,
            provider_name=e.provider_name,
            model_identifier=e.model_identifier,
            duration_ms=e.duration_ms,
            revision=e.revision,
            details=e.details_json or {},
            created_at=e.created_at,
        ).model_dump(mode="json")
        for e in sliced
    ]
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


def _collect_export_rows(db: Session, status_filter: str | None) -> list[dict[str, Any]]:
    stmt = select(Document).order_by(desc(Document.created_at))
    if status_filter and status_filter != "ALL":
        if status_filter == "REVIEWED":
            stmt = stmt.where(Document.status.in_(["APPROVED", "REJECTED"]))
        else:
            stmt = stmt.where(Document.status == status_filter)
    docs = db.scalars(stmt).all()
    rows: list[dict[str, Any]] = []
    for d in docs:
        ext = d.extractions[-1].extracted_data_json if d.extractions else {}
        val = d.validations[-1].result_json if d.validations else {}
        latest_rev = d.reviews[-1] if d.reviews else None
        rows.append(
            {
                "document_id": d.id,
                "filename": d.filename,
                "status": d.status,
                "revision": d.revision,
                "provider_used": d.provider_used,
                "model_identifier": d.model_identifier,
                "invoice_number": ext.get("invoice_number"),
                "vendor_name": ext.get("vendor_name"),
                "vendor_id": ext.get("vendor_id"),
                "invoice_date": ext.get("invoice_date"),
                "due_date": ext.get("due_date"),
                "po_number": ext.get("po_number"),
                "currency": ext.get("currency"),
                "subtotal": ext.get("subtotal"),
                "discounts": ext.get("discounts"),
                "tax": ext.get("tax"),
                "total": ext.get("total"),
                "highest_severity": d.highest_severity,
                "exception_count": d.exception_count,
                "exception_codes": ";".join(e.get("code", "") for e in val.get("exceptions", [])),
                "is_duplicate": d.is_duplicate,
                "reviewer": latest_rev.reviewer_name if latest_rev else "",
                "review_notes": latest_rev.notes if latest_rev else "",
                "processing_ms": d.processing_ms,
                "created_at": d.created_at.isoformat(),
            }
        )
    return rows


@router.get("/exports/csv")
def export_csv(
    status: str | None = Query(default="ALL"),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    rows = _collect_export_rows(db, status)
    headers = [
        "document_id",
        "filename",
        "status",
        "revision",
        "provider_used",
        "model_identifier",
        "invoice_number",
        "vendor_name",
        "vendor_id",
        "invoice_date",
        "due_date",
        "po_number",
        "currency",
        "subtotal",
        "discounts",
        "tax",
        "total",
        "highest_severity",
        "exception_count",
        "exception_codes",
        "is_duplicate",
        "reviewer",
        "review_notes",
        "processing_ms",
        "created_at",
    ]
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([sanitize_csv_cell(row.get(h)) for h in headers])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="invoice_intelligence_export.csv"'},
    )


@router.get("/exports/json")
def export_json(
    status: str | None = Query(default="ALL"),
    db: Session = Depends(get_db),
) -> JSONResponse:
    rows = _collect_export_rows(db, status)
    return JSONResponse(
        content={
            "count": len(rows),
            "filter": status or "ALL",
            "simulated_data_only": True,
            "records": rows,
        },
        headers={"Content-Disposition": 'attachment; filename="invoice_intelligence_export.json"'},
    )


@router.get("/evaluation")
def get_evaluation_report(settings: Settings = Depends(get_settings)) -> dict[str, Any]:
    eval_file = settings.repo_root / "reports" / "evaluation.json"
    if not eval_file.exists():
        return {
            "available": False,
            "message": "No evaluation report generated yet. Run scripts/run_evaluation.py to produce measured benchmark results.",
        }
    data = json.loads(eval_file.read_text(encoding="utf-8"))
    return {"available": True, **data}


@router.get("/session")
def session_info(request: Request) -> dict[str, Any]:
    return {"actor": request.state.actor, "role": request.state.role}


@router.post("/jobs", status_code=202)
async def submit_job(
    request: Request,
    file: UploadFile = File(...),
    provider: str = Form("deterministic", pattern="^(deterministic|ollama|hybrid|gemini)$"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    limit = settings.max_file_size_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "Invoice exceeds configured upload limit")
    if not detect_verified_mime_type(data):
        raise HTTPException(422, "Expected PDF, JPEG or PNG")
    job = UploadJob(
        actor=request.state.actor or "demo",
        filename=sanitize_filename(file.filename or "invoice"),
        provider=provider,
        payload=data,
    )
    db.add(job)
    db.commit()
    request.app.state.inbox.pending.set()
    return {"id": job.id, "status": "QUEUED"}


@router.get("/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = db.get(UploadJob, job_id)
    if not job:
        raise HTTPException(404, "Unknown job")
    return {"id": job.id, "status": job.status, "document_id": job.document_id, "error": job.error}


@router.post("/documents/{document_id}/stage-erp")
def stage_erp(
    request: Request, document_id: str, revision: int = Query(ge=1), db: Session = Depends(get_db)
) -> dict[str, Any]:
    return stage(db, document_id, revision, request.state.actor or "demo")
