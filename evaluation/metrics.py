"""Pure metric calculators for extraction accuracy, hallucination detection, and validation performance."""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from typing import Any

SCALAR_FIELDS = [
    "invoice_number",
    "vendor_name",
    "vendor_id",
    "invoice_date",
    "due_date",
    "po_number",
    "currency",
    "subtotal",
    "tax",
    "discounts",
    "total",
]
MONETARY_FIELDS = {"subtotal", "tax", "discounts", "total"}


def _norm_str(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    if not s or s.lower() in {"null", "none", "n/a"}:
        return None
    return re.sub(r"\s+", " ", s).lower()


def _parse_dec(v: Any) -> Decimal | None:
    if v is None:
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", str(v).replace(",", ""))
    if not cleaned or cleaned in {"-", ".", "-."}:
        return None
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _is_effectively_zero_discount(field: str, val: Any) -> bool:
    if field != "discounts":
        return False
    d = _parse_dec(val)
    return d is not None and d == Decimal("0.00")


def _value_supported_in_text(val: str, raw_text: str, is_money: bool = False) -> bool:
    """Check whether a predicted non-null value appears in the source document text."""
    if not raw_text:
        return False
    low_text = raw_text.lower()
    norm_val = _norm_str(val) or ""
    if not norm_val:
        return True
    if norm_val in low_text:
        return True
    if is_money:
        d = _parse_dec(val)
        if d is not None:
            for form in (f"{d:.2f}", f"{d:,.2f}"):
                if form in raw_text:
                    return True
    # Allow slight whitespace/punctuation differences for multi-word vendor names
    compact_text = re.sub(r"[^a-z0-9]", "", low_text)
    compact_val = re.sub(r"[^a-z0-9]", "", norm_val)
    return bool(len(compact_val) >= 3 and compact_val in compact_text)


def score_line_items(
    gt_items: list[dict[str, Any]],
    pred_items: list[dict[str, Any]],
) -> float:
    """Compute line-item matching accuracy (matched lines / max(len(gt), len(pred)))."""
    if not gt_items and not pred_items:
        return 1.0
    denom = max(len(gt_items), len(pred_items))
    if denom == 0:
        return 1.0

    used: set[int] = set()
    matched = 0
    for gt in gt_items:
        gt_desc = (_norm_str(gt.get("description")) or "")
        gt_qty = _parse_dec(gt.get("quantity"))
        gt_up = _parse_dec(gt.get("unit_price"))
        gt_lt = _parse_dec(gt.get("line_total"))

        best_idx: int | None = None
        best_sim = 0.0
        for idx, pr in enumerate(pred_items):
            if idx in used:
                continue
            pr_desc = (_norm_str(pr.get("description")) or "")
            sim = SequenceMatcher(None, gt_desc, pr_desc).ratio()
            if sim > best_sim:
                best_sim = sim
                best_idx = idx

        if best_idx is not None and best_sim >= 0.72:
            pr = pred_items[best_idx]
            pr_qty = _parse_dec(pr.get("quantity"))
            pr_up = _parse_dec(pr.get("unit_price"))
            pr_lt = _parse_dec(pr.get("line_total"))
            qty_ok = gt_qty == pr_qty
            up_ok = gt_up is not None and pr_up is not None and abs(gt_up - pr_up) <= Decimal("0.02")
            lt_ok = gt_lt is not None and pr_lt is not None and abs(gt_lt - pr_lt) <= Decimal("0.02")
            if qty_ok and up_ok and lt_ok:
                matched += 1
                used.add(best_idx)
    return matched / denom


def evaluate_single_extraction(
    gt_fields: dict[str, Any],
    pred_fields: dict[str, Any],
    raw_document_text: str,
) -> dict[str, Any]:
    """Compare one predicted extraction dict against independent ground truth."""
    exact_hits = 0
    norm_hits = 0
    money_hits = 0
    money_total = 0

    tp = 0
    fp = 0
    fn = 0

    missing_gt_total = 0
    missing_gt_correct = 0

    non_null_preds = 0
    unsupported_preds: list[str] = []
    mismatches: list[dict[str, Any]] = []

    for field in SCALAR_FIELDS:
        gt_raw = gt_fields.get(field)
        pred_raw = pred_fields.get(field)

        # Treat 0.00 discount as equivalent to null/absent when discount wasn't printed on the invoice
        gt_absent = gt_raw is None or _is_effectively_zero_discount(field, gt_raw)
        pred_absent = pred_raw is None or _is_effectively_zero_discount(field, pred_raw)

        is_money = field in MONETARY_FIELDS

        if gt_absent:
            missing_gt_total += 1
            if pred_absent:
                missing_gt_correct += 1
                exact_hits += 1
                norm_hits += 1
            else:
                fp += 1
                non_null_preds += 1
                unsupported_preds.append(f"{field}={pred_raw}")
                mismatches.append({"field": field, "expected": None, "predicted": pred_raw})
            continue

        # Ground truth is present
        if is_money:
            money_total += 1

        if pred_absent:
            fn += 1
            mismatches.append({"field": field, "expected": gt_raw, "predicted": None})
            continue

        non_null_preds += 1
        if not _value_supported_in_text(str(pred_raw), raw_document_text, is_money=is_money):
            unsupported_preds.append(f"{field}={pred_raw}")

        # Exact match
        exact_ok = str(gt_raw).strip() == str(pred_raw).strip()
        if is_money:
            gd, pd = _parse_dec(gt_raw), _parse_dec(pred_raw)
            norm_ok = gd is not None and pd is not None and abs(gd - pd) <= Decimal("0.01")
            if norm_ok:
                money_hits += 1
            exact_ok = exact_ok or (gd is not None and pd is not None and gd == pd)
        else:
            ng, np_ = _norm_str(gt_raw), _norm_str(pred_raw)
            norm_ok = ng == np_

        if exact_ok:
            exact_hits += 1
        if norm_ok:
            norm_hits += 1
            tp += 1
        else:
            fp += 1
            fn += 1
            mismatches.append({"field": field, "expected": gt_raw, "predicted": pred_raw})

    line_acc = score_line_items(gt_fields.get("line_items") or [], pred_fields.get("line_items") or [])

    return {
        "scalar_total": len(SCALAR_FIELDS),
        "exact_hits": exact_hits,
        "norm_hits": norm_hits,
        "money_hits": money_hits,
        "money_total": money_total,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "missing_gt_total": missing_gt_total,
        "missing_gt_correct": missing_gt_correct,
        "non_null_preds": non_null_preds,
        "unsupported_count": len(unsupported_preds),
        "unsupported_values": unsupported_preds,
        "line_item_accuracy": line_acc,
        "mismatches": mismatches,
    }


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(ordered[int(k)], 2)
    return round(ordered[f] * (c - k) + ordered[c] * (k - f), 2)


def safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0
