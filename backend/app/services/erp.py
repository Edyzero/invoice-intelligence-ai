"""Local simulated ERP inbox. Approval never triggers a payment."""

from typing import Any

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import AuditEvent, Document, ERPReceipt


def stage(db: Session, document_id: str, revision: int, actor: str) -> dict[str, Any]:
    doc = db.get(Document, document_id, with_for_update=True)
    if doc is None:
        raise HTTPException(404, "Unknown invoice")
    if doc.revision != revision or doc.status != "APPROVED":
        raise HTTPException(409, "Approve the current invoice revision before staging")
    if doc.is_duplicate or doc.exception_count or not doc.validations or not doc.validations[-1].is_valid:
        raise HTTPException(409, "Resolve all validation flags before staging")
    previous = db.get(ERPReceipt, document_id)
    if previous:
        if previous.revision != revision:
            raise HTTPException(409, "An earlier revision was staged. Reconcile it manually.")
        return previous.payload
    payload = {
        "receipt": f"SIM-{document_id}-{revision}",
        "simulated": True,
        "invoice": doc.invoice_number,
        "po": doc.po_number,
        "currency": doc.currency,
        "amount": doc.total_amount,
    }
    db.add(ERPReceipt(document_id=document_id, revision=revision, payload=payload))
    db.add(
        AuditEvent(
            document_id=document_id,
            filename=doc.filename,
            revision=revision,
            actor=actor,
            event_type="ERP_STAGED_SIMULATED",
            details_json=payload,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.get(ERPReceipt, document_id)
        if existing and existing.revision == revision:
            return existing.payload
        raise HTTPException(409, "Invoice already staged") from exc
    return payload
