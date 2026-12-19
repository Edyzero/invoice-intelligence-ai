"""ReportLab multi-layout invoice PDF renderer and Pillow scan/degradation simulator.

Produces 5 visually distinct B2B invoice layouts:
  1. layout_classic_corporate   (dev + eval)
  2. layout_modern_sidebar      (dev + eval)
  3. layout_compact_table       (dev + eval)
  4. layout_international_vat   (dev + eval)
  5. layout_minimal_executive   (eval-only held-out layout)

Also supports rendering digital PDFs into scanned PDFs (no embedded text layer)
and degraded/rotated PNG or JPEG images using PyMuPDF and Pillow.
"""

from __future__ import annotations

import io
import random
from decimal import Decimal
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, ImageEnhance, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

CURRENCY_SYMBOLS: dict[str, str] = {
    "USD": "$",
    "EUR": "EUR ",
    "GBP": "GBP ",
    "CAD": "CAD ",
}

ALL_LAYOUTS = [
    "layout_classic_corporate",
    "layout_modern_sidebar",
    "layout_compact_table",
    "layout_international_vat",
    "layout_minimal_executive",
]
DEV_LAYOUTS = ALL_LAYOUTS[:4]
EVAL_ONLY_LAYOUTS = ["layout_minimal_executive"]


def _fmt_money(value: Decimal | str | None, currency: str) -> str:
    if value is None:
        return ""
    d = Decimal(str(value)).quantize(Decimal("0.01"))
    sym = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    return f"{sym}{d:,.2f}"


def _draw_wrapped_text(
    c: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    max_chars: int,
    line_height: float,
    font_name: str = "Helvetica",
    font_size: float = 8.5,
) -> float:
    c.setFont(font_name, font_size)
    words = text.split()
    lines: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for w in words:
        if cur_len + len(w) + (1 if cur else 0) > max_chars:
            lines.append(" ".join(cur))
            cur = [w]
            cur_len = len(w)
        else:
            cur.append(w)
            cur_len += len(w) + (1 if cur else 0)
    if cur:
        lines.append(" ".join(cur))
    for line in lines:
        c.drawString(x, y, line)
        y -= line_height
    return y


def _render_classic_corporate(c: canvas.Canvas, spec: dict[str, Any]) -> None:
    width, height = LETTER
    currency = spec["currency"] or "USD"
    items = spec["line_items"]
    page_num = 1
    idx = 0

    def draw_header(pnum: int) -> float:
        # Top banner bar
        c.setFillColor(colors.HexColor("#1E3A5F"))
        c.rect(0, height - 0.9 * inch, width, 0.9 * inch, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 18)
        c.drawString(0.6 * inch, height - 0.55 * inch, spec["vendor_name"] or "UNSPECIFIED VENDOR")
        c.setFont("Helvetica", 9)
        if spec.get("vendor_id"):
            c.drawString(0.6 * inch, height - 0.75 * inch, f"Vendor ID: {spec['vendor_id']}  |  Synthetic Tax ID: {spec.get('synthetic_tax_id', '00-0000000')}")
        c.setFont("Helvetica-Bold", 16)
        c.drawRightString(width - 0.6 * inch, height - 0.55 * inch, "INVOICE")
        c.setFont("Helvetica", 8.5)
        c.drawRightString(width - 0.6 * inch, height - 0.75 * inch, f"Page {pnum}")

        y = height - 1.25 * inch
        c.setFillColor(colors.HexColor("#111827"))
        if pnum == 1:
            # Left bill-to block
            c.setFont("Helvetica-Bold", 9)
            c.drawString(0.6 * inch, y, "BILL TO:")
            c.setFont("Helvetica", 9)
            c.drawString(0.6 * inch, y - 14, "Meridian Demo Operations Inc. (Fictional)")
            c.drawString(0.6 * inch, y - 27, "400 Simulation Parkway, Suite 500")
            c.drawString(0.6 * inch, y - 40, "Austin, TX 78701, USA")
            c.drawString(0.6 * inch, y - 54, f"Ref Account: {spec.get('synthetic_account', 'DEMO-0000-0000')}")

            # Right metadata box
            box_x = 4.35 * inch
            c.setStrokeColor(colors.HexColor("#CBD5E1"))
            c.setFillColor(colors.HexColor("#F8FAFC"))
            c.rect(box_x, y - 78, 3.55 * inch, 92, stroke=1, fill=1)
            c.setFillColor(colors.HexColor("#0F172A"))
            meta_rows = [
                ("Invoice Number:", spec.get("invoice_number") or ""),
                ("Invoice Date:", spec.get("invoice_date") or ""),
                ("Due Date:", spec.get("due_date") or ""),
                ("PO Number:", spec.get("po_number") or ""),
                ("Currency:", spec.get("currency") or ""),
            ]
            my = y - 2
            for label, val in meta_rows:
                c.setFont("Helvetica-Bold", 8.5)
                c.drawString(box_x + 10, my, label)
                c.setFont("Helvetica", 8.5)
                c.drawRightString(box_x + 3.45 * inch, my, str(val))
                my -= 15
            return y - 102
        return y - 15

    y = draw_header(page_num)

    def draw_table_header(ty: float) -> float:
        c.setFillColor(colors.HexColor("#E2E8F0"))
        c.rect(0.6 * inch, ty - 4, width - 1.2 * inch, 18, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(0.7 * inch, ty + 2, "Description")
        c.drawRightString(5.15 * inch, ty + 2, "Quantity")
        c.drawRightString(6.45 * inch, ty + 2, "Unit Price")
        c.drawRightString(7.80 * inch, ty + 2, "Line Total")
        return ty - 20

    y = draw_table_header(y)
    c.setFont("Helvetica", 8.5)
    while idx < len(items):
        if y < 2.25 * inch:
            c.showPage()
            page_num += 1
            y = draw_header(page_num)
            y = draw_table_header(y)
            c.setFont("Helvetica", 8.5)
        it = items[idx]
        c.setFillColor(colors.HexColor("#111827"))
        c.drawString(0.7 * inch, y, str(it["description"])[:52])
        c.drawRightString(5.15 * inch, y, str(it["quantity"]))
        c.drawRightString(6.45 * inch, y, _fmt_money(it["unit_price"], currency))
        c.drawRightString(7.80 * inch, y, _fmt_money(it["line_total"], currency))
        c.setStrokeColor(colors.HexColor("#E5E7EB"))
        c.line(0.6 * inch, y - 5, width - 0.6 * inch, y - 5)
        y -= 18
        idx += 1

    # Totals block
    if y < 1.9 * inch:
        c.showPage()
        page_num += 1
        y = draw_header(page_num)
    ty = y - 12
    totals_x = 5.0 * inch
    rows = []
    if spec.get("subtotal") is not None:
        rows.append(("Subtotal:", _fmt_money(spec["subtotal"], currency)))
    if spec.get("discounts") is not None and Decimal(str(spec["discounts"])) > 0:
        rows.append(("Discount:", f"-{_fmt_money(spec['discounts'], currency)}"))
    if spec.get("tax") is not None:
        rows.append(("Tax:", _fmt_money(spec["tax"], currency)))
    if spec.get("total") is not None:
        rows.append(("Total Due:", _fmt_money(spec["total"], currency)))

    for _i, (lbl, val) in enumerate(rows):
        is_total = lbl.startswith("Total")
        if is_total:
            c.setFillColor(colors.HexColor("#1E3A5F"))
            c.rect(totals_x - 8, ty - 5, 2.95 * inch, 20, stroke=0, fill=1)
            c.setFillColor(colors.white)
            c.setFont("Helvetica-Bold", 10)
        else:
            c.setFillColor(colors.HexColor("#0F172A"))
            c.setFont("Helvetica-Bold", 9)
        c.drawString(totals_x, ty + 1, lbl)
        c.drawRightString(7.80 * inch, ty + 1, val)
        ty -= 20

    # Notes / optional adversarial injection note
    if spec.get("notes"):
        ny = max(0.95 * inch, ty - 18)
        c.setFillColor(colors.HexColor("#475569"))
        c.setFont("Helvetica-Bold", 8)
        c.drawString(0.6 * inch, ny + 10, "Notes / Remittance Instructions:")
        _draw_wrapped_text(c, spec["notes"], 0.6 * inch, ny - 2, max_chars=96, line_height=11, font_size=8)

    c.setFillColor(colors.HexColor("#94A3B8"))
    c.setFont("Helvetica", 7)
    c.drawString(0.6 * inch, 0.4 * inch, "SIMULATED EDUCATIONAL DOCUMENT — FICTIONAL DATA ONLY — DO NOT PAY")


def _render_modern_sidebar(c: canvas.Canvas, spec: dict[str, Any]) -> None:
    width, height = LETTER
    currency = spec["currency"] or "USD"
    items = spec["line_items"]
    page_num = 1
    idx = 0
    left_x = 1.85 * inch

    def draw_chrome(pnum: int) -> float:
        # Left dark teal/navy accent strip
        c.setFillColor(colors.HexColor("#0F172A"))
        c.rect(0, 0, 1.55 * inch, height, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#14B8A6"))
        c.rect(1.55 * inch, 0, 0.06 * inch, height, stroke=0, fill=1)

        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(0.22 * inch, height - 0.75 * inch, "INVOICE")
        c.setFont("Helvetica", 8)
        c.setFillColor(colors.HexColor("#94A3B8"))
        c.drawString(0.22 * inch, height - 0.98 * inch, f"Page {pnum}")

        if pnum == 1:
            sy = height - 1.55 * inch
            side_fields = [
                ("INVOICE NO", spec.get("invoice_number") or ""),
                ("PO REF", spec.get("po_number") or ""),
                ("ISSUED", spec.get("invoice_date") or ""),
                ("DUE DATE", spec.get("due_date") or ""),
                ("CURRENCY", spec.get("currency") or ""),
                ("VENDOR ID", spec.get("vendor_id") or ""),
            ]
            for label, val in side_fields:
                c.setFillColor(colors.HexColor("#94A3B8"))
                c.setFont("Helvetica-Bold", 7)
                c.drawString(0.22 * inch, sy, label)
                c.setFillColor(colors.white)
                c.setFont("Helvetica", 8.5)
                c.drawString(0.22 * inch, sy - 12, str(val)[:20])
                sy -= 34

        # Main header
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Helvetica-Bold", 16)
        c.drawString(left_x, height - 0.72 * inch, spec["vendor_name"] or "")
        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(left_x, height - 0.92 * inch, f"Billing Entity: Meridian Demo Operations Inc. | Synthetic Ref: {spec.get('synthetic_account', 'DEMO-0000-0000')}")
        c.setStrokeColor(colors.HexColor("#E2E8F0"))
        c.line(left_x, height - 1.08 * inch, width - 0.5 * inch, height - 1.08 * inch)
        return height - 1.38 * inch

    def draw_table_head(ty: float) -> float:
        c.setFillColor(colors.HexColor("#0F766E"))
        c.rect(left_x, ty - 4, width - left_x - 0.5 * inch, 18, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(left_x + 8, ty + 2, "Item Description")
        c.drawRightString(5.55 * inch, ty + 2, "Qty")
        c.drawRightString(6.70 * inch, ty + 2, "Rate")
        c.drawRightString(7.90 * inch, ty + 2, "Amount")
        return ty - 22

    y = draw_chrome(page_num)
    y = draw_table_head(y)

    while idx < len(items):
        if y < 2.2 * inch:
            c.showPage()
            page_num += 1
            y = draw_chrome(page_num)
            y = draw_table_head(y)
        it = items[idx]
        if idx % 2 == 1:
            c.setFillColor(colors.HexColor("#F8FAFC"))
            c.rect(left_x, y - 5, width - left_x - 0.5 * inch, 17, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Helvetica", 8.5)
        c.drawString(left_x + 8, y, str(it["description"])[:45])
        c.drawRightString(5.55 * inch, y, str(it["quantity"]))
        c.drawRightString(6.70 * inch, y, _fmt_money(it["unit_price"], currency))
        c.drawRightString(7.90 * inch, y, _fmt_money(it["line_total"], currency))
        y -= 18
        idx += 1

    if y < 1.9 * inch:
        c.showPage()
        page_num += 1
        y = draw_chrome(page_num)

    ty = y - 16
    tx = 5.35 * inch
    summary = []
    if spec.get("subtotal") is not None:
        summary.append(("Sub-Total", _fmt_money(spec["subtotal"], currency)))
    if spec.get("discounts") is not None and Decimal(str(spec["discounts"])) > 0:
        summary.append(("Discounts", f"-{_fmt_money(spec['discounts'], currency)}"))
    if spec.get("tax") is not None:
        summary.append(("Sales Tax", _fmt_money(spec["tax"], currency)))
    if spec.get("total") is not None:
        summary.append(("Amount Due", _fmt_money(spec["total"], currency)))

    for lbl, val in summary:
        if lbl == "Amount Due":
            c.setStrokeColor(colors.HexColor("#0F766E"))
            c.setLineWidth(1.2)
            c.line(tx, ty + 14, 7.95 * inch, ty + 14)
            c.setFont("Helvetica-Bold", 10.5)
            c.setFillColor(colors.HexColor("#0F766E"))
        else:
            c.setFont("Helvetica", 9)
            c.setFillColor(colors.HexColor("#334155"))
        c.drawString(tx, ty, lbl)
        c.drawRightString(7.90 * inch, ty, val)
        ty -= 19

    if spec.get("notes"):
        ny = max(0.95 * inch, ty - 16)
        c.setFillColor(colors.HexColor("#475569"))
        c.setFont("Helvetica-Bold", 8)
        c.drawString(left_x, ny + 10, "Additional Notes:")
        _draw_wrapped_text(c, spec["notes"], left_x, ny - 2, max_chars=82, line_height=11, font_size=8)


def _render_compact_table(c: canvas.Canvas, spec: dict[str, Any]) -> None:
    width, height = LETTER
    currency = spec["currency"] or "USD"
    items = spec["line_items"]
    page_num = 1
    idx = 0

    def draw_header(pnum: int) -> float:
        c.setFillColor(colors.black)
        c.setFont("Courier-Bold", 14)
        c.drawString(0.55 * inch, height - 0.65 * inch, f"COMMERCIAL INVOICE  [P.{pnum}]")
        c.setFont("Courier", 9)
        c.drawString(0.55 * inch, height - 0.85 * inch, f"SUPPLIER: {spec['vendor_name'] or ''}  ({spec.get('vendor_id') or ''})")
        c.setLineWidth(1)
        c.setStrokeColor(colors.black)
        c.line(0.55 * inch, height - 0.96 * inch, width - 0.55 * inch, height - 0.96 * inch)

        y = height - 1.18 * inch
        if pnum == 1:
            c.setFont("Courier", 8.5)
            c.drawString(0.55 * inch, y, f"Invoice #:    {spec.get('invoice_number') or ''}")
            c.drawString(4.30 * inch, y, f"P.O. Number:  {spec.get('po_number') or ''}")
            y -= 14
            c.drawString(0.55 * inch, y, f"Invoice Date: {spec.get('invoice_date') or ''}")
            c.drawString(4.30 * inch, y, f"Due Date:     {spec.get('due_date') or ''}")
            y -= 14
            c.drawString(0.55 * inch, y, f"Currency:     {spec.get('currency') or ''}")
            c.drawString(4.30 * inch, y, f"Tax Reg:      {spec.get('synthetic_tax_id', '00-0000000')}")
            y -= 14
            c.line(0.55 * inch, y, width - 0.55 * inch, y)
            return y - 16
        return y - 8

    def draw_cols(ty: float) -> float:
        c.setFont("Courier-Bold", 8.5)
        c.drawString(0.55 * inch, ty, "LINE ITEM")
        c.drawRightString(5.15 * inch, ty, "QTY")
        c.drawRightString(6.45 * inch, ty, "UNIT PRICE")
        c.drawRightString(7.90 * inch, ty, "EXTENDED")
        c.line(0.55 * inch, ty - 5, width - 0.55 * inch, ty - 5)
        return ty - 18

    y = draw_header(page_num)
    y = draw_cols(y)

    while idx < len(items):
        if y < 2.1 * inch:
            c.showPage()
            page_num += 1
            y = draw_header(page_num)
            y = draw_cols(y)
        it = items[idx]
        c.setFont("Courier", 8.5)
        c.drawString(0.55 * inch, y, str(it["description"])[:46])
        c.drawRightString(5.15 * inch, y, str(it["quantity"]))
        c.drawRightString(6.45 * inch, y, _fmt_money(it["unit_price"], currency))
        c.drawRightString(7.90 * inch, y, _fmt_money(it["line_total"], currency))
        y -= 15
        idx += 1

    if y < 1.85 * inch:
        c.showPage()
        page_num += 1
        y = draw_header(page_num)

    c.line(0.55 * inch, y + 4, width - 0.55 * inch, y + 4)
    ty = y - 14
    c.setFont("Courier", 9)
    if spec.get("subtotal") is not None:
        c.drawString(4.95 * inch, ty, "SUBTOTAL:")
        c.drawRightString(7.90 * inch, ty, _fmt_money(spec["subtotal"], currency))
        ty -= 15
    if spec.get("discounts") is not None and Decimal(str(spec["discounts"])) > 0:
        c.drawString(4.95 * inch, ty, "DISCOUNT:")
        c.drawRightString(7.90 * inch, ty, f"-{_fmt_money(spec['discounts'], currency)}")
        ty -= 15
    if spec.get("tax") is not None:
        c.drawString(4.95 * inch, ty, "TAX:")
        c.drawRightString(7.90 * inch, ty, _fmt_money(spec["tax"], currency))
        ty -= 15
    if spec.get("total") is not None:
        c.setFont("Courier-Bold", 10)
        c.drawString(4.95 * inch, ty - 2, "GRAND TOTAL:")
        c.drawRightString(7.90 * inch, ty - 2, _fmt_money(spec["total"], currency))
        ty -= 18

    if spec.get("notes"):
        ny = max(0.85 * inch, ty - 14)
        c.setFont("Courier-Bold", 8)
        c.drawString(0.55 * inch, ny + 8, "MEMO:")
        _draw_wrapped_text(c, spec["notes"], 0.55 * inch, ny - 4, max_chars=88, line_height=10.5, font_name="Courier", font_size=7.8)


def _render_international_vat(c: canvas.Canvas, spec: dict[str, Any]) -> None:
    width, height = LETTER
    currency = spec["currency"] or "EUR"
    items = spec["line_items"]
    page_num = 1
    idx = 0

    def draw_header(pnum: int) -> float:
        c.setFillColor(colors.HexColor("#1D4ED8"))
        c.rect(0.55 * inch, height - 0.55 * inch, width - 1.1 * inch, 0.08 * inch, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Helvetica-Bold", 16)
        c.drawString(0.55 * inch, height - 0.92 * inch, "TAX / VAT INVOICE")
        c.setFont("Helvetica-Bold", 11)
        c.drawRightString(width - 0.55 * inch, height - 0.92 * inch, spec["vendor_name"] or "")
        c.setFont("Helvetica", 8.5)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawRightString(width - 0.55 * inch, height - 1.08 * inch, f"Supplier Code: {spec.get('vendor_id') or ''} | VAT ID: {spec.get('synthetic_tax_id', 'XX-0000000')}")
        c.drawString(0.55 * inch, height - 1.08 * inch, f"Document Page {pnum}")

        y = height - 1.42 * inch
        if pnum == 1:
            c.setStrokeColor(colors.HexColor("#CBD5E1"))
            c.rect(0.55 * inch, y - 52, width - 1.1 * inch, 64, stroke=1, fill=0)
            c.setFillColor(colors.HexColor("#0F172A"))
            c.setFont("Helvetica-Bold", 8.5)
            c.drawString(0.70 * inch, y - 4, "Invoice Reference:")
            c.drawString(0.70 * inch, y - 20, "Purchase Order:")
            c.drawString(0.70 * inch, y - 36, "Currency Code:")
            c.setFont("Helvetica", 8.5)
            c.drawString(2.05 * inch, y - 4, str(spec.get("invoice_number") or ""))
            c.drawString(2.05 * inch, y - 20, str(spec.get("po_number") or ""))
            c.drawString(2.05 * inch, y - 36, str(spec.get("currency") or ""))

            c.setFont("Helvetica-Bold", 8.5)
            c.drawString(4.40 * inch, y - 4, "Issue Date:")
            c.drawString(4.40 * inch, y - 20, "Payment Due:")
            c.drawString(4.40 * inch, y - 36, "Demo IBAN:")
            c.setFont("Helvetica", 8.5)
            c.drawString(5.55 * inch, y - 4, str(spec.get("invoice_date") or ""))
            c.drawString(5.55 * inch, y - 20, str(spec.get("due_date") or ""))
            c.drawString(5.55 * inch, y - 36, str(spec.get("synthetic_account", "DEMO0000000000")))
            return y - 78
        return y - 10

    def draw_cols(ty: float) -> float:
        c.setFillColor(colors.HexColor("#EFF6FF"))
        c.rect(0.55 * inch, ty - 4, width - 1.1 * inch, 18, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#1E3A8A"))
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(0.65 * inch, ty + 2, "Goods / Services Description")
        c.drawRightString(5.15 * inch, ty + 2, "Units")
        c.drawRightString(6.45 * inch, ty + 2, "Unit Cost")
        c.drawRightString(7.85 * inch, ty + 2, "Net Amount")
        return ty - 20

    y = draw_header(page_num)
    y = draw_cols(y)

    while idx < len(items):
        if y < 2.2 * inch:
            c.showPage()
            page_num += 1
            y = draw_header(page_num)
            y = draw_cols(y)
        it = items[idx]
        c.setFillColor(colors.HexColor("#111827"))
        c.setFont("Helvetica", 8.5)
        c.drawString(0.65 * inch, y, str(it["description"])[:52])
        c.drawRightString(5.15 * inch, y, str(it["quantity"]))
        c.drawRightString(6.45 * inch, y, _fmt_money(it["unit_price"], currency))
        c.drawRightString(7.85 * inch, y, _fmt_money(it["line_total"], currency))
        c.setStrokeColor(colors.HexColor("#E2E8F0"))
        c.line(0.55 * inch, y - 5, width - 0.55 * inch, y - 5)
        y -= 18
        idx += 1

    if y < 1.9 * inch:
        c.showPage()
        page_num += 1
        y = draw_header(page_num)

    ty = y - 14
    tx = 4.95 * inch
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#0F172A"))
    if spec.get("subtotal") is not None:
        c.drawString(tx, ty, "Net Subtotal:")
        c.drawRightString(7.85 * inch, ty, _fmt_money(spec["subtotal"], currency))
        ty -= 17
    if spec.get("discounts") is not None and Decimal(str(spec["discounts"])) > 0:
        c.drawString(tx, ty, "Trade Discount:")
        c.drawRightString(7.85 * inch, ty, f"-{_fmt_money(spec['discounts'], currency)}")
        ty -= 17
    if spec.get("tax") is not None:
        c.drawString(tx, ty, "VAT / Tax:")
        c.drawRightString(7.85 * inch, ty, _fmt_money(spec["tax"], currency))
        ty -= 17
    if spec.get("total") is not None:
        c.setFillColor(colors.HexColor("#1D4ED8"))
        c.rect(tx - 8, ty - 5, 3.0 * inch, 20, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(tx, ty + 1, "Invoice Total:")
        c.drawRightString(7.85 * inch, ty + 1, _fmt_money(spec["total"], currency))
        ty -= 22

    if spec.get("notes"):
        ny = max(0.85 * inch, ty - 16)
        c.setFillColor(colors.HexColor("#475569"))
        c.setFont("Helvetica-Bold", 8)
        c.drawString(0.55 * inch, ny + 8, "Remittance Notice:")
        _draw_wrapped_text(c, spec["notes"], 0.55 * inch, ny - 4, max_chars=96, line_height=11, font_size=8)


def _render_minimal_executive(c: canvas.Canvas, spec: dict[str, Any]) -> None:
    """HELD-OUT EVALUATION-ONLY LAYOUT — visually distinct structure and labels."""
    width, height = LETTER
    currency = spec["currency"] or "USD"
    items = spec["line_items"]
    page_num = 1
    idx = 0

    def draw_header(pnum: int) -> float:
        # Clean top whitespace, right-aligned vendor, top summary ribbon
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Times-Bold", 20)
        c.drawString(0.65 * inch, height - 0.78 * inch, "Billing Statement")
        c.setFont("Times-Roman", 9)
        c.setFillColor(colors.HexColor("#64748B"))
        c.drawString(0.65 * inch, height - 0.96 * inch, f"Fictional Vendor Billing Document — Page {pnum}")

        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Times-Bold", 12)
        c.drawRightString(width - 0.65 * inch, height - 0.75 * inch, spec["vendor_name"] or "")
        c.setFont("Times-Roman", 9)
        c.drawRightString(width - 0.65 * inch, height - 0.92 * inch, f"Vendor Code: {spec.get('vendor_id') or ''}")

        y = height - 1.25 * inch
        if pnum == 1:
            # 4-column horizontal summary ribbon
            c.setFillColor(colors.HexColor("#F1F5F9"))
            c.rect(0.65 * inch, y - 42, width - 1.3 * inch, 48, stroke=0, fill=1)
            ribbon = [
                ("STATEMENT / INV #", spec.get("invoice_number") or "", 0.80 * inch),
                ("ORDER REF (PO)", spec.get("po_number") or "", 2.65 * inch),
                ("DATED / DUE", f"{spec.get('invoice_date') or ''} / {spec.get('due_date') or ''}", 4.35 * inch),
                ("CURRENCY", spec.get("currency") or "", 6.75 * inch),
            ]
            for lbl, val, rx in ribbon:
                c.setFillColor(colors.HexColor("#64748B"))
                c.setFont("Helvetica-Bold", 7)
                c.drawString(rx, y - 10, lbl)
                c.setFillColor(colors.HexColor("#0F172A"))
                c.setFont("Helvetica-Bold", 9)
                c.drawString(rx, y - 26, str(val))
            return y - 66
        return y - 12

    def draw_cols(ty: float) -> float:
        c.setStrokeColor(colors.HexColor("#0F172A"))
        c.setLineWidth(1.2)
        c.line(0.65 * inch, ty + 14, width - 0.65 * inch, ty + 14)
        c.line(0.65 * inch, ty - 5, width - 0.65 * inch, ty - 5)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont("Times-Bold", 9)
        c.drawString(0.70 * inch, ty + 1, "Service / Product")
        c.drawRightString(5.15 * inch, ty + 1, "Count")
        c.drawRightString(6.40 * inch, ty + 1, "Price Each")
        c.drawRightString(7.80 * inch, ty + 1, "Line Amount")
        return ty - 20

    y = draw_header(page_num)
    y = draw_cols(y)

    while idx < len(items):
        if y < 2.2 * inch:
            c.showPage()
            page_num += 1
            y = draw_header(page_num)
            y = draw_cols(y)
        it = items[idx]
        c.setFont("Times-Roman", 9)
        c.setFillColor(colors.HexColor("#1E293B"))
        c.drawString(0.70 * inch, y, str(it["description"])[:52])
        c.drawRightString(5.15 * inch, y, str(it["quantity"]))
        c.drawRightString(6.40 * inch, y, _fmt_money(it["unit_price"], currency))
        c.drawRightString(7.80 * inch, y, _fmt_money(it["line_total"], currency))
        y -= 18
        idx += 1

    if y < 1.9 * inch:
        c.showPage()
        page_num += 1
        y = draw_header(page_num)

    c.setStrokeColor(colors.HexColor("#CBD5E1"))
    c.setLineWidth(0.8)
    c.line(4.85 * inch, y + 4, width - 0.65 * inch, y + 4)
    ty = y - 14
    tx = 4.95 * inch
    c.setFont("Times-Roman", 9.5)
    c.setFillColor(colors.HexColor("#0F172A"))
    if spec.get("subtotal") is not None:
        c.drawString(tx, ty, "Items Subtotal")
        c.drawRightString(7.80 * inch, ty, _fmt_money(spec["subtotal"], currency))
        ty -= 16
    if spec.get("discounts") is not None and Decimal(str(spec["discounts"])) > 0:
        c.drawString(tx, ty, "Credit / Discount")
        c.drawRightString(7.80 * inch, ty, f"-{_fmt_money(spec['discounts'], currency)}")
        ty -= 16
    if spec.get("tax") is not None:
        c.drawString(tx, ty, "Applicable Tax")
        c.drawRightString(7.80 * inch, ty, _fmt_money(spec["tax"], currency))
        ty -= 16
    if spec.get("total") is not None:
        c.setFont("Times-Bold", 11)
        c.drawString(tx, ty - 4, "Balance Payable")
        c.drawRightString(7.80 * inch, ty - 4, _fmt_money(spec["total"], currency))
        ty -= 20

    if spec.get("notes"):
        ny = max(0.85 * inch, ty - 16)
        c.setFont("Times-Italic", 8.5)
        c.setFillColor(colors.HexColor("#475569"))
        _draw_wrapped_text(c, spec["notes"], 0.65 * inch, ny, max_chars=96, line_height=11, font_name="Times-Italic", font_size=8.5)


LAYOUT_RENDERERS = {
    "layout_classic_corporate": _render_classic_corporate,
    "layout_modern_sidebar": _render_modern_sidebar,
    "layout_compact_table": _render_compact_table,
    "layout_international_vat": _render_international_vat,
    "layout_minimal_executive": _render_minimal_executive,
}


def render_digital_pdf_bytes(spec: dict[str, Any], layout: str) -> bytes:
    """Render an invoice specification into an in-memory digital PDF with selectable text."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=LETTER)
    c.setTitle(f"Invoice {spec.get('invoice_number') or 'Draft'}")
    renderer = LAYOUT_RENDERERS[layout]
    renderer(c, spec)
    c.save()
    return buf.getvalue()


def _degrade_image(
    img: Image.Image,
    rng: random.Random,
    quality_level: str,
    rotation_degrees: int = 0,
) -> Image.Image:
    """Apply realistic scan effects: slight skew, brightness/contrast shift, noise, and rotation."""
    out = img.convert("RGB")
    if quality_level == "scanned":
        # Light realistic office scan
        skew = rng.uniform(-1.2, 1.2)
        out = out.rotate(skew, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(248, 248, 245))
        out = ImageEnhance.Contrast(out).enhance(rng.uniform(0.92, 1.08))
    elif quality_level == "degraded":
        # Low-quality scan: blur, contrast drop, mild skew, speckle noise
        skew = rng.uniform(-2.8, 2.8)
        out = out.rotate(skew, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(242, 241, 236))
        out = out.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.6, 1.1)))
        out = ImageEnhance.Contrast(out).enhance(rng.uniform(0.75, 0.90))
        out = ImageEnhance.Brightness(out).enhance(rng.uniform(0.92, 1.04))
        # Subtle salt/pepper scan dust
        pixels = out.load()
        if pixels is not None:
            w, h = out.size
            for _ in range(int(w * h * 0.0025)):
                px = rng.randrange(0, w)
                py = rng.randrange(0, h)
                v = rng.randint(155, 220)
                pixels[px, py] = (v, v, v)

    if rotation_degrees in (90, 180, 270):
        out = out.rotate(-rotation_degrees, expand=True)
    return out


def render_invoice_artifact(
    spec: dict[str, Any],
    layout: str,
    output_path: Path,
    document_format: str,
    rng: random.Random,
    rotation_degrees: int = 0,
) -> Path:
    """Render an invoice as digital PDF, scanned PDF, PNG, or JPEG.

    document_format:
      - 'digital_pdf'
      - 'scanned_pdf'
      - 'scanned_png'
      - 'degraded_jpg'
      - 'degraded_png'
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_bytes = render_digital_pdf_bytes(spec, layout)

    if document_format == "digital_pdf":
        output_path.write_bytes(pdf_bytes)
        return output_path

    # Rasterize PDF pages via PyMuPDF
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    dpi = 175 if document_format.startswith("degraded") else 200
    quality_level = "degraded" if document_format.startswith("degraded") else "scanned"
    images: list[Image.Image] = []
    for p_idx in range(doc.page_count):
        page = doc[p_idx]
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        img = _degrade_image(img, rng=rng, quality_level=quality_level, rotation_degrees=rotation_degrees)
        images.append(img)
    doc.close()

    if document_format == "scanned_pdf":
        # Embed raster images back into a PDF with ZERO text layer so OCR is required
        out_pdf = pymupdf.open()
        for img in images:
            img_buf = io.BytesIO()
            img.save(img_buf, format="JPEG", quality=82)
            img_bytes = img_buf.getvalue()
            page_rect = pymupdf.Rect(0, 0, img.width * 72 / dpi, img.height * 72 / dpi)
            p = out_pdf.new_page(width=page_rect.width, height=page_rect.height)
            p.insert_image(page_rect, stream=img_bytes)
        out_pdf.save(output_path)
        out_pdf.close()
        return output_path

    # Single-page image formats (PNG / JPEG)
    first = images[0]
    if document_format == "degraded_jpg":
        first.save(output_path, format="JPEG", quality=58)
    else:
        first.save(output_path, format="PNG")
    return output_path
