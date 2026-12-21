"""Stage 2 evidence grounding: map extracted fields back to source pages, snippets, and bounding boxes."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.pipeline.ingestion import IngestedDocument
from app.schemas.invoice import ExtractedInvoiceSchema, FieldEvidence


def _norm_token(s: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", s.lower())


def _money_variants(val: str) -> set[str]:
    variants = {_norm_token(val)}
    try:
        d = Decimal(re.sub(r"[^0-9.\-]", "", val))
        variants.add(_norm_token(f"{d:.2f}"))
        variants.add(_norm_token(f"{d:,.2f}"))
        variants.add(_norm_token(f"${d:,.2f}"))
        variants.add(_norm_token(f"${d:.2f}"))
    except (InvalidOperation, ValueError):
        pass
    return {v for v in variants if v}


def _merge_boxes(boxes: list[list[float]]) -> list[float]:
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes)
    y1 = max(b[3] for b in boxes)
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


def _find_field_evidence(
    field_name: str,
    value: str,
    ingested: IngestedDocument,
    is_money: bool = False,
) -> FieldEvidence | None:
    target_tokens = [_norm_token(t) for t in value.split() if _norm_token(t)]
    money_forms = _money_variants(value) if is_money else set()
    if not target_tokens and not money_forms:
        return None

    # Search the last page first for amounts because invoices often end with a summary.
    pages_order = list(reversed(ingested.pages)) if is_money else list(ingested.pages)

    for page in pages_order:
        wboxes = page.word_boxes
        if not wboxes:
            continue

        if is_money:
            # Prefer later occurrences when an amount appears in both a line item and the summary.
            for wb in reversed(wboxes):
                nt = _norm_token(wb["text"])
                if nt in money_forms or any(nt.endswith(mf) and len(mf) >= 4 for mf in money_forms):
                    return FieldEvidence(
                        field=field_name,
                        value=value,
                        page_number=page.page_number,
                        source_text=wb["text"],
                        bbox=wb["bbox"],
                        confidence=float(wb.get("conf", 0.9)),
                    )
        else:
            # Compare non-monetary fields against consecutive OCR words.
            seq_len = len(target_tokens)
            norm_words = [_norm_token(wb["text"]) for wb in wboxes]
            for i in range(len(norm_words)):
                # A single token may also appear inside a larger OCR word.
                if seq_len == 1 and (norm_words[i] == target_tokens[0] or target_tokens[0] in norm_words[i]):
                    return FieldEvidence(
                        field=field_name,
                        value=value,
                        page_number=page.page_number,
                        source_text=wboxes[i]["text"],
                        bbox=wboxes[i]["bbox"],
                        confidence=float(wboxes[i].get("conf", 0.95)),
                    )
                # Allow partial matches for longer tokens and tolerate some missing words.
                if seq_len > 1 and i + seq_len <= len(norm_words):
                    window = norm_words[i : i + seq_len]
                    matches = sum(1 for a, b in zip(window, target_tokens, strict=False) if a == b or (len(b) >= 4 and b in a))
                    if matches >= max(2, int(seq_len * 0.75)):
                        matched_boxes = [wboxes[j]["bbox"] for j in range(i, i + seq_len)]
                        snippet = " ".join(wboxes[j]["text"] for j in range(i, i + seq_len))
                        avg_conf = sum(float(wboxes[j].get("conf", 0.9)) for j in range(i, i + seq_len)) / seq_len
                        return FieldEvidence(
                            field=field_name,
                            value=value,
                            page_number=page.page_number,
                            source_text=snippet,
                            bbox=_merge_boxes(matched_boxes),
                            confidence=round(avg_conf, 3),
                        )

    return FieldEvidence(
        field=field_name,
        value=value,
        page_number=1,
        source_text=None,
        bbox=None,
        confidence=0.0,
    )


def ground_extraction_evidence(
    extracted: ExtractedInvoiceSchema,
    ingested: IngestedDocument,
) -> list[FieldEvidence]:
    """Attach page numbers, source text snippets, and bounding boxes to extracted fields."""
    evidence: list[FieldEvidence] = []
    scalar_fields: list[tuple[str, bool]] = [
        ("invoice_number", False),
        ("vendor_name", False),
        ("vendor_id", False),
        ("invoice_date", False),
        ("due_date", False),
        ("po_number", False),
        ("currency", False),
        ("subtotal", True),
        ("discounts", True),
        ("tax", True),
        ("total", True),
    ]
    for field_name, is_money in scalar_fields:
        val = getattr(extracted, field_name)
        if val is None or str(val).strip() == "":
            continue
        ev = _find_field_evidence(field_name, str(val), ingested, is_money=is_money)
        if ev is not None:
            evidence.append(ev)
    return evidence
