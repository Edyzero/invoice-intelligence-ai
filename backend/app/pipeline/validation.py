"""Stage 3: Deterministic Python Decimal validation, PO reconciliation, and duplicate detection.

The language model NEVER performs authoritative financial calculations or approval decisions.
All arithmetic uses Decimal with ROUND_HALF_UP quantization.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import detect_prompt_injection_signals
from app.db.models import Document, PurchaseOrder, Vendor
from app.db.seed import normalize_name
from app.schemas.invoice import (
    DuplicateMatch,
    ExtractedInvoiceSchema,
    POLineComparison,
    POMatchResult,
    ValidationExceptionItem,
    ValidationResultSchema,
)

SUPPORTED_CURRENCIES = {"USD", "EUR", "GBP", "CAD", "AUD", "CHF", "JPY"}
TWO_DP = Decimal("0.01")
SEVERITY_RANK = {"NONE": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "CRITICAL": 4}


def parse_decimal(value: str | Decimal | int | float | None) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)
    cleaned = re.sub(r"[^0-9.\-]", "", str(value).replace(",", ""))
    if not cleaned or cleaned in {"-", ".", "-."}:
        return None
    try:
        return Decimal(cleaned).quantize(TWO_DP, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def parse_qty_decimal(value: str | Decimal | int | float | None) -> Decimal | None:
    if value is None:
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", str(value).replace(",", ""))
    if not cleaned or cleaned in {"-", ".", "-."}:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    raw = value.strip()
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        pass
    # Handle MM/DD/YYYY or DD/MM/YYYY fallback if ISO not found
    m = re.match(r"^(\d{4})[/-](\d{1,2})[/-](\d{1,2})$", raw)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def _max_severity(exceptions: list[ValidationExceptionItem]) -> str:
    best = "NONE"
    for exc in exceptions:
        if SEVERITY_RANK[exc.severity] > SEVERITY_RANK[best]:
            best = exc.severity
    return best


def validate_invoice_fields(
    extracted: ExtractedInvoiceSchema,
    raw_document_text: str = "",
    db: Session | None = None,
    settings: Settings | None = None,
    ocr_confidence: float | None = None,
) -> tuple[list[ValidationExceptionItem], Decimal | None, Decimal | None, list[str]]:
    """Run pure deterministic field, arithmetic, currency, date, vendor, and injection checks."""
    cfg = settings or get_settings()
    money_tol = Decimal(str(cfg.money_tolerance_abs)).quantize(TWO_DP)
    exceptions: list[ValidationExceptionItem] = []

    # 1. Prompt-injection telemetry check (document text is untrusted data)
    injection_signals = detect_prompt_injection_signals(raw_document_text)
    if injection_signals:
        exceptions.append(
            ValidationExceptionItem(
                code="PROMPT_INJECTION_DETECTED",
                severity="HIGH",
                field="notes",
                message=(
                    "Untrusted document text contains instruction-like directives attempting to "
                    "override validation or authorization. Directives were ignored; manual review required."
                ),
                actual="; ".join(injection_signals[:3]),
            )
        )

    # 2. Required fields & incomplete document check
    missing_required = []
    if not extracted.invoice_number:
        missing_required.append("invoice_number")
        exceptions.append(
            ValidationExceptionItem(
                code="MISSING_REQUIRED_FIELD",
                severity="HIGH",
                field="invoice_number",
                message="Invoice number is missing and must be verified before processing.",
            )
        )
    if not extracted.vendor_name:
        missing_required.append("vendor_name")
        exceptions.append(
            ValidationExceptionItem(
                code="MISSING_REQUIRED_FIELD",
                severity="HIGH",
                field="vendor_name",
                message="Vendor name is missing.",
            )
        )
    if not extracted.invoice_date:
        missing_required.append("invoice_date")
        exceptions.append(
            ValidationExceptionItem(
                code="MISSING_REQUIRED_FIELD",
                severity="MEDIUM",
                field="invoice_date",
                message="Invoice date is missing.",
            )
        )
    if not extracted.total:
        missing_required.append("total")
        exceptions.append(
            ValidationExceptionItem(
                code="MISSING_REQUIRED_FIELD",
                severity="HIGH",
                field="total",
                message="Invoice total amount is missing.",
            )
        )

    missing_structural = sum(
        1 for v in (extracted.due_date, extracted.subtotal, extracted.tax) if v is None
    )
    if missing_structural >= 2:
        exceptions.append(
            ValidationExceptionItem(
                code="INCOMPLETE_DOCUMENT",
                severity="HIGH",
                field="document",
                message="Document is missing multiple financial breakdown fields (due date, subtotal, or tax).",
            )
        )

    # 3. Currency validation
    currency = (extracted.currency or "").upper().strip()
    if not currency or currency not in SUPPORTED_CURRENCIES:
        exceptions.append(
            ValidationExceptionItem(
                code="INVALID_CURRENCY",
                severity="MEDIUM",
                field="currency",
                message=f"Unsupported or missing ISO-4217 currency code: '{extracted.currency}'.",
                expected=", ".join(sorted(SUPPORTED_CURRENCIES)),
                actual=extracted.currency,
            )
        )

    # 4. Date validation
    inv_dt = parse_iso_date(extracted.invoice_date)
    due_dt = parse_iso_date(extracted.due_date)
    if extracted.invoice_date and inv_dt is None:
        exceptions.append(
            ValidationExceptionItem(
                code="INVALID_DATE",
                severity="MEDIUM",
                field="invoice_date",
                message=f"Invoice date '{extracted.invoice_date}' is not a valid ISO date.",
                actual=extracted.invoice_date,
            )
        )
    if extracted.due_date and due_dt is None:
        exceptions.append(
            ValidationExceptionItem(
                code="INVALID_DATE",
                severity="LOW",
                field="due_date",
                message=f"Due date '{extracted.due_date}' is not a valid ISO date.",
                actual=extracted.due_date,
            )
        )
    if inv_dt and due_dt and due_dt < inv_dt:
        exceptions.append(
            ValidationExceptionItem(
                code="INVALID_DATE_RANGE",
                severity="MEDIUM",
                field="due_date",
                message="Due date precedes invoice issue date.",
                expected=f">= {inv_dt.isoformat()}",
                actual=due_dt.isoformat(),
            )
        )

    # 5. Line-item & subtotal Decimal arithmetic
    computed_subtotal: Decimal | None = None
    if extracted.line_items:
        line_sum = Decimal("0.00")
        valid_lines = 0
        for idx, item in enumerate(extracted.line_items, start=1):
            qty = parse_qty_decimal(item.quantity)
            unit_p = parse_decimal(item.unit_price)
            lt = parse_decimal(item.line_total)
            if qty is not None and unit_p is not None:
                expected_lt = (qty * unit_p).quantize(TWO_DP, rounding=ROUND_HALF_UP)
                if lt is not None and abs(expected_lt - lt) > money_tol:
                    exceptions.append(
                        ValidationExceptionItem(
                            code="LINE_ARITHMETIC_MISMATCH",
                            severity="HIGH",
                            field=f"line_items[{idx - 1}].line_total",
                            message=f"Line {idx} ({item.description or 'item'}) total does not equal qty * unit_price.",
                            expected=str(expected_lt),
                            actual=str(lt),
                        )
                    )
                line_sum += lt if lt is not None else expected_lt
                valid_lines += 1
            elif lt is not None:
                line_sum += lt
                valid_lines += 1
        if valid_lines > 0:
            computed_subtotal = line_sum.quantize(TWO_DP, rounding=ROUND_HALF_UP)

    subtotal_val = parse_decimal(extracted.subtotal)
    discounts_val = parse_decimal(extracted.discounts) or Decimal("0.00")
    tax_val = parse_decimal(extracted.tax)
    total_val = parse_decimal(extracted.total)

    if computed_subtotal is not None and subtotal_val is not None and abs(computed_subtotal - subtotal_val) > money_tol:
        exceptions.append(
            ValidationExceptionItem(
                code="SUBTOTAL_MISMATCH",
                severity="HIGH",
                field="subtotal",
                message="Stated subtotal does not match the sum of line-item totals.",
                expected=str(computed_subtotal),
                actual=str(subtotal_val),
            )
        )

    # 6. Total arithmetic: subtotal - discounts + tax == total
    computed_total: Decimal | None = None
    if subtotal_val is not None and tax_val is not None:
        computed_total = (subtotal_val - discounts_val + tax_val).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        if total_val is not None and abs(computed_total - total_val) > money_tol:
            exceptions.append(
                ValidationExceptionItem(
                    code="TOTAL_CALCULATION_MISMATCH",
                    severity="CRITICAL",
                    field="total",
                    message="Invoice total does not equal (subtotal - discounts + tax).",
                    expected=str(computed_total),
                    actual=str(total_val),
                )
            )
    elif subtotal_val is not None and total_val is not None and tax_val is None:
        computed_total = (subtotal_val - discounts_val).quantize(TWO_DP, rounding=ROUND_HALF_UP)

    if tax_val is not None and tax_val < Decimal("0.00"):
        exceptions.append(
            ValidationExceptionItem(
                code="TAX_CALCULATION_MISMATCH",
                severity="HIGH",
                field="tax",
                message="Tax amount cannot be negative.",
                expected=">= 0.00",
                actual=str(tax_val),
            )
        )

    # 7. Vendor master lookup
    if db is not None and (extracted.vendor_id or extracted.vendor_name):
        vendor: Vendor | None = None
        if extracted.vendor_id:
            vendor = db.scalar(select(Vendor).where(Vendor.vendor_code == extracted.vendor_id.strip()))
        if vendor is None and extracted.vendor_name:
            norm = normalize_name(extracted.vendor_name)
            vendor = db.scalar(select(Vendor).where(Vendor.normalized_name == norm))
            if vendor is None:
                # Fuzzy fallback for minor OCR typos on known vendors
                all_vendors = db.scalars(select(Vendor)).all()
                best_ratio = 0.0
                for cand in all_vendors:
                    ratio = SequenceMatcher(None, norm, cand.normalized_name).ratio()
                    if ratio > best_ratio:
                        best_ratio = ratio
                        if ratio >= 0.86:
                            vendor = cand
        if vendor is None:
            exceptions.append(
                ValidationExceptionItem(
                    code="UNKNOWN_VENDOR",
                    severity="HIGH",
                    field="vendor_name",
                    message=f"Vendor '{extracted.vendor_name or extracted.vendor_id}' is not registered in the approved vendor master.",
                    actual=extracted.vendor_name or extracted.vendor_id,
                )
            )

    # 8. Low OCR quality alert (routes degraded scans for human verification)
    if ocr_confidence is not None and ocr_confidence < 75.0:
        exceptions.append(
            ValidationExceptionItem(
                code="LOW_OCR_CONFIDENCE",
                severity="MEDIUM",
                field="document",
                message=f"Low OCR confidence ({ocr_confidence:.1f}%). Verify extracted values against original scan.",
                expected=">= 75.0%",
                actual=f"{ocr_confidence:.1f}%",
            )
        )

    return exceptions, computed_subtotal, computed_total, injection_signals


def match_purchase_order(
    extracted: ExtractedInvoiceSchema,
    db: Session | None,
    settings: Settings | None = None,
) -> tuple[POMatchResult, list[ValidationExceptionItem]]:
    """Deterministically reconcile extracted invoice against a stored Purchase Order."""
    cfg = settings or get_settings()
    money_tol = Decimal(str(cfg.money_tolerance_abs)).quantize(TWO_DP)
    price_tol_pct = Decimal(str(cfg.price_tolerance_pct)) / Decimal("100")
    qty_tol_pct = Decimal(str(cfg.quantity_tolerance_pct)) / Decimal("100")
    exceptions: list[ValidationExceptionItem] = []

    if not extracted.po_number:
        exceptions.append(
            ValidationExceptionItem(
                code="MISSING_PURCHASE_ORDER",
                severity="HIGH",
                field="po_number",
                message="Invoice does not reference a Purchase Order number.",
            )
        )
        return POMatchResult(matched=False, summary="No purchase order number found on invoice."), exceptions

    if db is None:
        return POMatchResult(matched=False, po_number=extracted.po_number, summary="Database unavailable for PO lookup."), exceptions

    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == extracted.po_number.strip()))
    if po is None:
        exceptions.append(
            ValidationExceptionItem(
                code="MISSING_PURCHASE_ORDER",
                severity="HIGH",
                field="po_number",
                message=f"Referenced Purchase Order '{extracted.po_number}' does not exist in ERP records.",
                actual=extracted.po_number,
            )
        )
        return (
            POMatchResult(
                matched=False,
                po_number=extracted.po_number,
                summary=f"Purchase Order {extracted.po_number} was not found.",
            ),
            exceptions,
        )

    # Currency match check
    inv_curr = (extracted.currency or "").upper().strip()
    if inv_curr and inv_curr != po.currency.upper():
        exceptions.append(
            ValidationExceptionItem(
                code="CURRENCY_MISMATCH",
                severity="HIGH",
                field="currency",
                message=f"Invoice currency ({inv_curr}) does not match Purchase Order currency ({po.currency}).",
                expected=po.currency,
                actual=inv_curr,
            )
        )

    # Tax verification against expected PO tax rate
    subtotal_val = parse_decimal(extracted.subtotal)
    discounts_val = parse_decimal(extracted.discounts) or Decimal("0.00")
    tax_val = parse_decimal(extracted.tax)
    expected_rate = Decimal(str(po.expected_tax_rate))
    if subtotal_val is not None and tax_val is not None:
        taxable_base = max(Decimal("0.00"), subtotal_val - discounts_val)
        expected_tax = (taxable_base * expected_rate).quantize(TWO_DP, rounding=ROUND_HALF_UP)
        # Tolerance accounts for rounding differences across line items
        tax_tol = max(money_tol, Decimal("0.05"))
        if abs(expected_tax - tax_val) > tax_tol:
            exceptions.append(
                ValidationExceptionItem(
                    code="TAX_CALCULATION_MISMATCH",
                    severity="HIGH",
                    field="tax",
                    message=(
                        f"Stated tax ({tax_val}) does not match expected tax ({expected_tax}) "
                        f"at PO tax rate {expected_rate * 100:.2f}%."
                    ),
                    expected=str(expected_tax),
                    actual=str(tax_val),
                )
            )

    # Line-item matching
    po_lines: list[dict[str, Any]] = list(po.line_items_json or [])
    used_po_indices: set[int] = set()
    comparisons: list[POLineComparison] = []
    qty_flagged = False
    price_flagged = False
    unmatched_lines = 0

    for inv_item in extracted.line_items:
        desc = (inv_item.description or "").strip()
        best_idx: int | None = None
        best_score = 0.0
        for p_idx, p_line in enumerate(po_lines):
            if p_idx in used_po_indices:
                continue
            score = SequenceMatcher(None, desc.lower(), str(p_line.get("description", "")).lower()).ratio()
            if score > best_score:
                best_score = score
                best_idx = p_idx

        if best_idx is not None and best_score >= 0.55:
            used_po_indices.add(best_idx)
            p_line = po_lines[best_idx]
            po_q = parse_qty_decimal(p_line.get("quantity"))
            inv_q = parse_qty_decimal(inv_item.quantity)
            po_up = parse_decimal(p_line.get("unit_price"))
            inv_up = parse_decimal(inv_item.unit_price)

            line_status: str = "MATCH"
            if po_q is not None and inv_q is not None:
                allowed_q_diff = (po_q * qty_tol_pct)
                if abs(inv_q - po_q) > allowed_q_diff:
                    line_status = "QTY_MISMATCH"
                    if not qty_flagged:
                        exceptions.append(
                            ValidationExceptionItem(
                                code="QUANTITY_DISCREPANCY",
                                severity="HIGH",
                                field="line_items",
                                message=f"Quantity mismatch on '{p_line['description']}': invoiced {inv_q} vs PO {po_q}.",
                                expected=str(po_q),
                                actual=str(inv_q),
                            )
                        )
                        qty_flagged = True

            if po_up is not None and inv_up is not None:
                allowed_p_diff = max(money_tol, (po_up * price_tol_pct).quantize(TWO_DP, rounding=ROUND_HALF_UP))
                if abs(inv_up - po_up) > allowed_p_diff:
                    line_status = "PRICE_MISMATCH"
                    if not price_flagged:
                        exceptions.append(
                            ValidationExceptionItem(
                                code="UNIT_PRICE_DISCREPANCY",
                                severity="HIGH",
                                field="line_items",
                                message=f"Unit price mismatch on '{p_line['description']}': invoiced {inv_up} vs PO {po_up}.",
                                expected=str(po_up),
                                actual=str(inv_up),
                            )
                        )
                        price_flagged = True

            comparisons.append(
                POLineComparison(
                    description=str(p_line.get("description", desc)),
                    po_quantity=str(p_line.get("quantity")),
                    invoice_quantity=inv_item.quantity,
                    po_unit_price=str(p_line.get("unit_price")),
                    invoice_unit_price=inv_item.unit_price,
                    po_line_total=str(p_line.get("line_total")),
                    invoice_line_total=inv_item.line_total,
                    status=line_status,  # type: ignore[arg-type]
                )
            )
        else:
            unmatched_lines += 1
            comparisons.append(
                POLineComparison(
                    description=desc or "(Unnamed invoice line)",
                    po_quantity=None,
                    invoice_quantity=inv_item.quantity,
                    po_unit_price=None,
                    invoice_unit_price=inv_item.unit_price,
                    po_line_total=None,
                    invoice_line_total=inv_item.line_total,
                    status="UNMATCHED_INVOICE_LINE",
                )
            )

    # Note any PO lines missing on invoice
    for p_idx, p_line in enumerate(po_lines):
        if p_idx not in used_po_indices:
            comparisons.append(
                POLineComparison(
                    description=str(p_line.get("description", "")),
                    po_quantity=str(p_line.get("quantity")),
                    invoice_quantity=None,
                    po_unit_price=str(p_line.get("unit_price")),
                    invoice_unit_price=None,
                    po_line_total=str(p_line.get("line_total")),
                    invoice_line_total=None,
                    status="MISSING_ON_INVOICE",
                )
            )

    if unmatched_lines > 0:
        exceptions.append(
            ValidationExceptionItem(
                code="PO_LINE_MISMATCH",
                severity="MEDIUM",
                field="line_items",
                message=f"{unmatched_lines} invoice line item(s) could not be matched to Purchase Order {po.po_number}.",
                expected=f"{len(po_lines)} PO lines",
                actual=f"{len(extracted.line_items)} invoice lines ({unmatched_lines} unmatched)",
            )
        )

    summary = (
        f"Matched Purchase Order {po.po_number} ({po.vendor_name}, {po.currency} {po.total}) "
        f"with {len(exceptions)} discrepancy finding(s)."
    )
    return (
        POMatchResult(
            matched=True,
            po_number=po.po_number,
            po_vendor_code=po.vendor_code,
            po_vendor_name=po.vendor_name,
            po_currency=po.currency,
            po_subtotal=po.subtotal,
            po_tax=po.tax,
            po_total=po.total,
            po_status=po.status,
            line_comparisons=comparisons,
            summary=summary,
        ),
        exceptions,
    )


def check_duplicate_invoices(
    current_document_id: str,
    sha256: str,
    extracted: ExtractedInvoiceSchema,
    db: Session | None,
) -> tuple[list[DuplicateMatch], list[ValidationExceptionItem]]:
    """Detect exact SHA-256 duplicates and semantic duplicates against prior documents."""
    if db is None:
        return [], []

    duplicates: list[DuplicateMatch] = []
    exceptions: list[ValidationExceptionItem] = []

    # 1. Exact SHA-256 duplicate
    exact_docs = db.scalars(
        select(Document).where(Document.sha256 == sha256, Document.id != current_document_id)
    ).all()
    for d in exact_docs:
        duplicates.append(
            DuplicateMatch(
                matched_document_id=d.id,
                matched_filename=d.filename,
                matched_invoice_number=d.invoice_number,
                match_type="EXACT_SHA256",
                similarity_note="Identical file SHA-256 digest detected.",
            )
        )
    if exact_docs:
        exceptions.append(
            ValidationExceptionItem(
                code="EXACT_DUPLICATE",
                severity="CRITICAL",
                field="document",
                message=f"Exact duplicate file detected (matches document '{exact_docs[0].filename}').",
                actual=sha256[:16],
            )
        )

    # 2. Semantic duplicate: same normalized invoice number + vendor name (excluding exact matches already listed)
    exact_ids = {d.id for d in exact_docs}
    if extracted.invoice_number:
        norm_inv = extracted.invoice_number.strip().upper()
        norm_vendor = normalize_name(extracted.vendor_name or "")
        candidates = db.scalars(
            select(Document).where(
                Document.id != current_document_id,
                Document.invoice_number.is_not(None),
            )
        ).all()
        semantic_hits: list[Document] = []
        for cand in candidates:
            if cand.id in exact_ids:
                continue
            cand_inv = (cand.invoice_number or "").strip().upper()
            cand_vendor = normalize_name(cand.vendor_name or "")
            if cand_inv == norm_inv and (not norm_vendor or not cand_vendor or SequenceMatcher(None, norm_vendor, cand_vendor).ratio() >= 0.75):
                semantic_hits.append(cand)
                duplicates.append(
                    DuplicateMatch(
                        matched_document_id=cand.id,
                        matched_filename=cand.filename,
                        matched_invoice_number=cand.invoice_number,
                        match_type="SEMANTIC_VENDOR_INVOICE",
                        similarity_note=(
                            f"Matching invoice number '{cand.invoice_number}' for vendor '{cand.vendor_name}'."
                        ),
                    )
                )
        if semantic_hits:
            exceptions.append(
                ValidationExceptionItem(
                    code="SEMANTIC_DUPLICATE",
                    severity="HIGH",
                    field="invoice_number",
                    message=(
                        f"Potential duplicate invoice number '{extracted.invoice_number}' already processed "
                        f"in '{semantic_hits[0].filename}'."
                    ),
                    actual=extracted.invoice_number,
                )
            )

    return duplicates, exceptions


def assemble_validation_result(
    field_exceptions: list[ValidationExceptionItem],
    po_match: POMatchResult,
    po_exceptions: list[ValidationExceptionItem],
    duplicates: list[DuplicateMatch],
    dup_exceptions: list[ValidationExceptionItem],
    computed_subtotal: Decimal | None,
    computed_total: Decimal | None,
    injection_signals: list[str],
) -> ValidationResultSchema:
    """Combine all Stage 3 checks into the authoritative deterministic ValidationResultSchema."""
    all_exceptions = [*field_exceptions, *po_exceptions, *dup_exceptions]
    highest = _max_severity(all_exceptions)
    is_valid = len(all_exceptions) == 0

    if any(e.code in {"EXACT_DUPLICATE", "PROMPT_INJECTION_DETECTED"} for e in all_exceptions):
        recommended = "REJECT_RECOMMENDED"
    elif len(all_exceptions) > 0:
        recommended = "NEEDS_HUMAN_REVIEW"
    else:
        recommended = "READY_FOR_APPROVAL"

    return ValidationResultSchema(
        is_valid=is_valid,
        highest_severity=highest,  # type: ignore[arg-type]
        recommended_action=recommended,  # type: ignore[arg-type]
        exceptions=all_exceptions,
        po_match=po_match,
        duplicates=duplicates,
        computed_subtotal=str(computed_subtotal) if computed_subtotal is not None else None,
        computed_total=str(computed_total) if computed_total is not None else None,
        prompt_injection_signals=injection_signals,
    )
