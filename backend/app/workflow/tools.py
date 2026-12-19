"""Approved read-only lookup tools for the invoice inspection workflow.

Security invariant: NO tool in this module can approve invoices, execute payments,
modify purchase orders, or bypass deterministic validation rules.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Document, PurchaseOrder, Vendor
from app.db.seed import normalize_name


def lookup_purchase_order(db: Session, po_number: str) -> dict[str, Any] | None:
    """Read-only lookup of a purchase order by PO number."""
    if not po_number:
        return None
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == po_number.strip()))
    if po is None:
        return None
    return {
        "po_number": po.po_number,
        "vendor_code": po.vendor_code,
        "vendor_name": po.vendor_name,
        "currency": po.currency,
        "expected_tax_rate": po.expected_tax_rate,
        "subtotal": po.subtotal,
        "tax": po.tax,
        "total": po.total,
        "status": po.status,
        "line_count": len(po.line_items_json or []),
    }


def lookup_vendor(db: Session, vendor_code: str | None = None, vendor_name: str | None = None) -> dict[str, Any] | None:
    """Read-only lookup of an approved vendor by vendor code or normalized name."""
    vendor: Vendor | None = None
    if vendor_code:
        vendor = db.scalar(select(Vendor).where(Vendor.vendor_code == vendor_code.strip()))
    if vendor is None and vendor_name:
        vendor = db.scalar(select(Vendor).where(Vendor.normalized_name == normalize_name(vendor_name)))
    if vendor is None:
        return None
    return {
        "vendor_code": vendor.vendor_code,
        "name": vendor.name,
        "default_currency": vendor.default_currency,
        "status": vendor.status,
    }


def search_prior_invoices(
    db: Session,
    exclude_document_id: str,
    sha256: str | None = None,
    invoice_number: str | None = None,
) -> list[dict[str, Any]]:
    """Read-only search for previously processed documents matching hash or invoice number."""
    matches: list[dict[str, Any]] = []
    seen: set[str] = set()
    if sha256:
        for d in db.scalars(select(Document).where(Document.sha256 == sha256, Document.id != exclude_document_id)).all():
            seen.add(d.id)
            matches.append({"document_id": d.id, "filename": d.filename, "invoice_number": d.invoice_number, "match": "sha256"})
    if invoice_number:
        for d in db.scalars(
            select(Document).where(Document.invoice_number == invoice_number.strip(), Document.id != exclude_document_id)
        ).all():
            if d.id not in seen:
                matches.append({"document_id": d.id, "filename": d.filename, "invoice_number": d.invoice_number, "match": "invoice_number"})
    return matches


APPROVED_READ_ONLY_TOOLS = {
    "lookup_purchase_order": lookup_purchase_order,
    "lookup_vendor": lookup_vendor,
    "search_prior_invoices": search_prior_invoices,
}
