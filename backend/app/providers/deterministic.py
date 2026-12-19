"""Deterministic offline OCR + rules extraction baseline.

Uses general B2B invoice patterns on extracted PDF/OCR text without relying on
any language model. Immune to prompt injection and always available offline.
"""

from __future__ import annotations

import re
import time
from typing import Any

from app.pipeline.ingestion import IngestedDocument, is_tesseract_available
from app.providers.base import ExtractionProvider, RawExtractionResult
from app.schemas.invoice import ExtractedInvoiceSchema, LineItemExtracted, ProviderStatusResponse

MONEY_NUM_RE = re.compile(r"(?:-?\s*(?:\$|EUR|GBP|CAD|USD)\s*)?(\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})")
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
CURRENCY_CODE_RE = re.compile(r"\b(USD|EUR|GBP|CAD|AUD|CHF|JPY)\b")
VENDOR_ID_RE = re.compile(r"\b(VND-\d{4,})\b", re.IGNORECASE)
PO_TOKEN_RE = re.compile(r"\b(PO-\d{4}-\d{4,})\b", re.IGNORECASE)
INV_TOKEN_RE = re.compile(r"\b(INV-[A-Z0-9]+-\d{3,})\b", re.IGNORECASE)

# A label must end before the next letter. Without this, "INVOICE   Nordic Fiber" parses as
# the label "Invoice No" followed by the value "rdic".
INVOICE_LABEL_RE = re.compile(
    r"Invoice\s*(?:(?:Number|No\.?|Reference)(?![A-Z])|#)\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{3,28})",
    re.IGNORECASE,
)

# Title banners that share a row with the supplier name, e.g. "TAX / VAT INVOICE   Acme Ltd."
TITLE_BANNER_RE = re.compile(r"^(?:TAX\s*/\s*VAT\s+)?INVOICE\b", re.IGNORECASE)

# Sidebar layouts put a header value on the same row as a table line, separated by a column gap:
# "2026-03-11   Rackmount Power Supply   3   EUR 674.00   EUR 2,022.00".
SIDEBAR_VALUE_RE = re.compile(
    r"^(?:INV-[A-Z0-9]+-\d{3,}|PO-\d{4}-\d{4,}|VND-\d{4,}|\d{4}-\d{2}-\d{2}|USD|EUR|GBP|CAD)\s{2,}(?=[A-Z])",
    re.IGNORECASE,
)

# v1 produced the published benchmark. v1.1 adds the three patterns above.
MODEL_IDENTIFIER = "deterministic-rules-v1.1"

# Line item row pattern: description ... qty ... unit_price ... line_total
LINE_ITEM_RE = re.compile(
    r"^(?P<desc>[A-Za-z][A-Za-z0-9\s\-\(\)/,&.+]{4,60}?)\s+"
    r"(?P<qty>\d{1,4})\s+"
    r"(?:(?:\$|EUR|GBP|CAD|USD)\s*)?(?P<unit>\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s+"
    r"(?:(?:\$|EUR|GBP|CAD|USD)\s*)?(?P<total>\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})\s*$"
)


def _clean_money(raw: str | None) -> str | None:
    if not raw:
        return None
    m = MONEY_NUM_RE.search(raw)
    if not m:
        return None
    return m.group(1).replace(",", "")


def _search_labeled_line(lines: list[str], patterns: list[re.Pattern[str]], allow_next_line: bool = True) -> str | None:
    for idx, line in enumerate(lines):
        for pat in patterns:
            m = pat.search(line)
            if m:
                val = m.group(1).strip()
                if val:
                    return val
                if allow_next_line and idx + 1 < len(lines):
                    nxt = lines[idx + 1].strip()
                    if nxt and ":" not in nxt:
                        return nxt
    return None


def _extract_money_by_labels(lines: list[str], label_regexes: list[str]) -> str | None:
    # Scan bottom-up so summary totals are preferred over body mentions
    for line in reversed(lines):
        for rx in label_regexes:
            m = re.search(rx + r"[:\s]+(-?\s*(?:\$|EUR|GBP|CAD|USD)?\s*\d{1,3}(?:,\d{3})*\.\d{2})", line, re.IGNORECASE)
            if m:
                cleaned = _clean_money(m.group(1))
                if cleaned:
                    return cleaned
    return None


class DeterministicOCRProvider(ExtractionProvider):
    name = "deterministic"
    display_name = "Deterministic OCR + Rules Baseline"
    mode = "deterministic"
    cloud_service = False

    def get_status(self) -> ProviderStatusResponse:
        tess = is_tesseract_available()
        reason = (
            "Ready offline (PyMuPDF text extraction + Tesseract OCR + regex/table heuristics)."
            if tess
            else "Ready for digital PDFs (Tesseract OCR binary not found on PATH for scanned images)."
        )
        return ProviderStatusResponse(
            name=self.name,
            display_name=self.display_name,
            mode=self.mode,
            model_identifier=MODEL_IDENTIFIER,
            available=True,
            cloud_service=False,
            reason=reason,
            privacy_note="100% local deterministic processing. No external network calls.",
        )

    def extract(self, ingested: IngestedDocument, timeout_s: float = 45.0) -> RawExtractionResult:
        t0 = time.perf_counter()
        all_lines: list[str] = []
        for page in ingested.pages:
            for ln in page.raw_text.splitlines():
                stripped = ln.strip()
                if stripped:
                    all_lines.append(stripped)

        full_text = "\n".join(all_lines)

        # 1. Invoice number
        inv_num = _search_labeled_line(all_lines, [INVOICE_LABEL_RE])
        if inv_num and inv_num.lower() in {"date", "due", "po", "currency", "number", "page"}:
            inv_num = None
        if not inv_num:
            m_inv = INV_TOKEN_RE.search(full_text)
            if m_inv:
                inv_num = m_inv.group(1)

        # 2. PO number
        po_num = _search_labeled_line(
            all_lines,
            [
                re.compile(r"(?:P\.?O\.?\s*(?:Number|No\.?|#|Ref)?|Purchase\s*Order)\s*[:#]?\s*(PO-[A-Z0-9\-]{4,24})", re.IGNORECASE),
            ],
        )
        if not po_num:
            m_po = PO_TOKEN_RE.search(full_text)
            if m_po:
                po_num = m_po.group(1)

        # 3. Vendor ID
        vendor_id: str | None = None
        m_vid = VENDOR_ID_RE.search(full_text)
        if m_vid:
            vendor_id = m_vid.group(1).upper()

        # 4. Vendor Name
        vendor_name: str | None = None
        m_sup = re.search(r"SUPPLIER\s*:\s*([^(\n]+)", full_text, re.IGNORECASE)
        if m_sup:
            vendor_name = m_sup.group(1).strip()
        if not vendor_name:
            # Look at top header lines excluding boilerplate titles
            skip_tokens = (
                "INVOICE",
                "TAX / VAT",
                "COMMERCIAL INVOICE",
                "BILLING STATEMENT",
                "PAGE ",
                "BILL TO",
                "MERIDIAN DEMO",
                "VENDOR ID",
                "SUPPLIER CODE",
                "DOCUMENT PAGE",
                "FICTIONAL VENDOR",
                "INVOICE NO",
                "PO REF",
                "ISSUED",
                "DUE DATE",
                "CURRENCY",
                "STATEMENT",
                "GOODS / SERVICES",
            )
            for ln in all_lines[:15]:
                upper = ln.upper()
                if any(upper.startswith(sk) for sk in skip_tokens):
                    # Handle banner lines where "INVOICE" shares a row with the vendor name
                    banner = TITLE_BANNER_RE.match(ln)
                    if banner and not re.match(r"INVOICE NO\b", upper) and len(ln) > 14:
                        candidate = ln[banner.end() :].strip(" |-:")
                        if len(candidate) >= 5 and not candidate.upper().startswith(("NUMBER", "DATE", "REF", "#")):
                            vendor_name = candidate
                            break
                    continue
                if "INVOICE" in upper and len(ln) > 25:
                    # Handle banner line like "Northstar Industrial Supply Co. INVOICE"
                    cleaned = re.sub(r"\bINVOICE\b", "", ln, flags=re.IGNORECASE).strip(" |-")
                    cleaned = re.sub(r"\bTAX\s*/\s*VAT\b", "", cleaned, flags=re.IGNORECASE).strip(" |-")
                    if len(cleaned) >= 5:
                        vendor_name = cleaned
                        break
                if re.search(r"(Co\.|LLC|Inc\.|Corp\.|Ltd\.|GmbH|Group|Supply|Systems|Services|Equipment|Labs|Instruments|Tools|Consulting|Solutions|Parts|Controls|Media|Electronics|Fasteners|Components|Analytics|Robotics|Packaging|Bearings|Optics|Unregistered)", ln):
                    cleaned = re.sub(r"Billing Entity:.*$", "", ln).strip()
                    cleaned = re.sub(r"TAX\s*/\s*VAT\s+INVOICE", "", cleaned, flags=re.IGNORECASE).strip()
                    cleaned = re.sub(r"\bINVOICE\b", "", cleaned, flags=re.IGNORECASE).strip(" |-")
                    if len(cleaned) >= 4:
                        vendor_name = cleaned
                        break

        # 5. Dates (invoice_date, due_date)
        invoice_date = _search_labeled_line(
            all_lines,
            [
                re.compile(r"(?:Invoice\s*Date|Issue\s*Date|ISSUED)\s*[:#]?\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE),
            ],
        )
        due_date = _search_labeled_line(
            all_lines,
            [
                re.compile(r"(?:Due\s*Date|Payment\s*Due)\s*[:#]?\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE),
            ],
        )
        if not invoice_date or not due_date:
            # Handle multi-column sidebar or inline date ordering fallback
            found_dates = DATE_RE.findall(full_text)
            if not invoice_date and len(found_dates) >= 1:
                invoice_date = found_dates[0]
            if (
                not due_date
                and len(found_dates) >= 2
                and re.search(r"\bdue\b", full_text, re.IGNORECASE)
                and found_dates[1] != invoice_date
            ):
                due_date = found_dates[1]

        # 6. Currency
        currency = _search_labeled_line(
            all_lines,
            [
                re.compile(r"Currency(?:\s*Code)?\s*[:#]?\s*(USD|EUR|GBP|CAD|AUD|CHF|JPY)\b", re.IGNORECASE),
            ],
        )
        if currency:
            currency = currency.upper()
        else:
            m_curr = CURRENCY_CODE_RE.search(full_text)
            if m_curr:
                currency = m_curr.group(1).upper()
            elif "$" in full_text:
                currency = "USD"

        # 7. Monetary totals
        subtotal = _extract_money_by_labels(all_lines, [r"(?:Net\s+)?Sub-?Total"])
        discounts = _extract_money_by_labels(all_lines, [r"(?:Trade\s+)?Discounts?"])
        tax = _extract_money_by_labels(all_lines, [r"(?:Sales\s+|VAT\s*/\s*)?Tax"])
        total = _extract_money_by_labels(
            all_lines,
            [r"(?:Total\s+Due|Amount\s+Due|Grand\s+Total|Invoice\s+Total)"],
        )

        # 8. Line items
        line_items: list[LineItemExtracted] = []
        for raw_line in all_lines:
            ln = SIDEBAR_VALUE_RE.sub("", raw_line)
            # Skip summary/header rows
            if re.match(r"^(Description|Item Description|LINE ITEM|Goods|Service|Subtotal|Sub-Total|Tax|Total|Amount Due|Grand Total|Invoice Total|Discount)", ln, re.IGNORECASE):
                continue
            m = LINE_ITEM_RE.match(ln)
            if m:
                desc = m.group("desc").strip()
                if len(desc) >= 4:
                    line_items.append(
                        LineItemExtracted(
                            description=desc,
                            quantity=m.group("qty"),
                            unit_price=m.group("unit").replace(",", ""),
                            line_total=m.group("total").replace(",", ""),
                        )
                    )

        extracted = ExtractedInvoiceSchema(
            invoice_number=inv_num,
            vendor_name=vendor_name,
            vendor_id=vendor_id,
            invoice_date=invoice_date,
            due_date=due_date,
            po_number=po_num,
            currency=currency,
            subtotal=subtotal,
            tax=tax,
            discounts=discounts,
            total=total,
            line_items=line_items,
        )

        latency_ms = int((time.perf_counter() - t0) * 1000)
        raw_output: dict[str, Any] = {
            "engine": MODEL_IDENTIFIER,
            "line_count_scanned": len(all_lines),
            "ocr_used": ingested.ocr_used,
            "extracted_raw": extracted.model_dump(),
        }
        return RawExtractionResult(
            extracted=extracted,
            raw_output=raw_output,
            provider_name=self.name,
            model_identifier=MODEL_IDENTIFIER,
            latency_ms=latency_ms,
            prompt_tokens=None,
            completion_tokens=None,
            estimated_cost_usd=0.0,
        )
