"""Stage 1: Document ingestion, magic-byte validation, orientation normalization, PDF text & Tesseract OCR."""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf
import pytesseract
from PIL import Image, ImageOps
from pytesseract import Output

from app.core.config import Settings, get_settings
from app.core.security import detect_verified_mime_type, sanitize_filename

INVOICE_ORIENTATION_KEYWORDS = {
    "invoice",
    "total",
    "subtotal",
    "tax",
    "date",
    "vendor",
    "amount",
    "quantity",
    "qty",
    "po",
    "billing",
    "statement",
    "due",
    "currency",
    "description",
    "price",
}


class IngestionError(ValueError):
    """Raised when uploaded document violates file type, size, or page constraints."""


@dataclass
class IngestedPage:
    page_number: int
    image_path: Path | None
    width: int
    height: int
    rotation_applied: int
    ocr_used: bool
    ocr_confidence: float | None
    raw_text: str
    word_boxes: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class IngestedDocument:
    document_id: str
    filename: str
    stored_path: Path | None
    mime_type: str
    file_size_bytes: int
    sha256: str
    page_count: int
    raw_bytes: bytes
    pages: list[IngestedPage]

    @property
    def full_text(self) -> str:
        parts = []
        for p in self.pages:
            parts.append(f"--- PAGE {p.page_number} ---\n{p.raw_text}")
        return "\n\n".join(parts)

    @property
    def ocr_used(self) -> bool:
        return any(p.ocr_used for p in self.pages)

    @property
    def avg_ocr_confidence(self) -> float | None:
        confs = [p.ocr_confidence for p in self.pages if p.ocr_confidence is not None]
        if not confs:
            return None
        return round(sum(confs) / len(confs), 2)


def _configure_tesseract(settings: Settings) -> bool:
    """Configure pytesseract executable path if available."""
    if settings.tesseract_cmd and Path(settings.tesseract_cmd).exists():
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
        return True
    found = shutil.which("tesseract")
    if found:
        pytesseract.pytesseract.tesseract_cmd = found
        return True
    win_default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if win_default.exists():
        pytesseract.pytesseract.tesseract_cmd = str(win_default)
        return True
    return False


def is_tesseract_available(settings: Settings | None = None) -> bool:
    return _configure_tesseract(settings or get_settings())


def _ocr_single_image(img: Image.Image) -> tuple[str, list[dict[str, Any]], float]:
    """Run Tesseract OCR on a PIL image and return (text, normalized word boxes, mean confidence)."""
    gray = ImageOps.grayscale(img)
    # Gentle autocontrast improves degraded/low-contrast scans without destroying clean scans
    enhanced = ImageOps.autocontrast(gray, cutoff=1)
    w, h = enhanced.size
    data = pytesseract.image_to_data(
        enhanced,
        config="--psm 6",
        output_type=Output.DICT,
    )
    word_boxes: list[dict[str, Any]] = []
    confs: list[float] = []
    # Reconstruct text grouped by (block, par, line)
    line_map: dict[tuple[int, int, int], list[tuple[int, str]]] = {}

    n = len(data["text"])
    for i in range(n):
        txt = (data["text"][i] or "").strip()
        if not txt:
            continue
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1.0
        if conf >= 0:
            confs.append(conf)
        left = int(data["left"][i])
        top = int(data["top"][i])
        bw = int(data["width"][i])
        bh = int(data["height"][i])
        word_boxes.append(
            {
                "text": txt,
                "bbox": [
                    round(max(0.0, left / w), 4),
                    round(max(0.0, top / h), 4),
                    round(min(1.0, (left + bw) / w), 4),
                    round(min(1.0, (top + bh) / h), 4),
                ],
                "conf": round(max(0.0, conf) / 100.0, 3),
            }
        )
        key = (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i]))
        line_map.setdefault(key, []).append((left, txt))

    lines: list[str] = []
    for key in sorted(line_map.keys()):
        sorted_words = [t for _, t in sorted(line_map[key], key=lambda x: x[0])]
        lines.append(" ".join(sorted_words))
    raw_text = "\n".join(lines)
    mean_conf = round(sum(confs) / len(confs), 2) if confs else 0.0
    return raw_text, word_boxes, mean_conf


def _score_ocr_orientation(text: str, conf: float) -> float:
    tokens = {t.lower() for t in re.findall(r"[A-Za-z]{2,}", text)}
    kw_hits = len(tokens & INVOICE_ORIENTATION_KEYWORDS)
    alnum_words = len(re.findall(r"[A-Za-z0-9]{3,}", text))
    return kw_hits * 25.0 + min(alnum_words, 60) * 0.5 + conf * 0.2


def _ocr_with_orientation_normalization(img: Image.Image) -> tuple[Image.Image, int, str, list[dict[str, Any]], float]:
    """Detect rotated scans (90/180/270) and normalize upright before returning OCR results."""
    w, h = img.size
    # If image is landscape (wider than tall), 90 or 270 deg rotation is very likely for letter invoices
    candidates = [90, 270, 0, 180] if w > h * 1.1 else [0, 90, 270, 180]

    best_tuple: tuple[float, Image.Image, int, str, list[dict[str, Any]], float] | None = None
    for idx, ccw_angle in enumerate(candidates):
        rotated = img if ccw_angle == 0 else img.rotate(ccw_angle, expand=True)
        text, boxes, conf = _ocr_single_image(rotated)
        score = _score_ocr_orientation(text, conf)
        if best_tuple is None or score > best_tuple[0]:
            best_tuple = (score, rotated, ccw_angle, text, boxes, conf)
        # Early exit if first orientation already has strong invoice keywords and good confidence
        if idx == 0 and score >= 95.0 and conf >= 55.0:
            break
        if score >= 140.0 and conf >= 65.0:
            break

    assert best_tuple is not None
    _, best_img, best_angle, best_text, best_boxes, best_conf = best_tuple
    return best_img, best_angle, best_text, best_boxes, best_conf


def _extract_pdf_embedded_words(page: pymupdf.Page) -> tuple[str, list[dict[str, Any]]]:
    """Extract embedded text and normalized word bounding boxes from a digital PDF page."""
    rect = page.rect
    pw, ph = max(rect.width, 1.0), max(rect.height, 1.0)
    words = page.get_text("words")  # (x0, y0, x1, y1, word, block_no, line_no, word_no)
    word_boxes: list[dict[str, Any]] = []
    # Group into visual lines by vertical midpoint bucket, preserving wide column gaps
    row_groups: list[tuple[float, list[tuple[float, float, str]]]] = []

    for w_item in words:
        x0, y0, x1, y1, txt = float(w_item[0]), float(w_item[1]), float(w_item[2]), float(w_item[3]), str(w_item[4]).strip()
        if not txt:
            continue
        word_boxes.append(
            {
                "text": txt,
                "bbox": [
                    round(max(0.0, x0 / pw), 4),
                    round(max(0.0, y0 / ph), 4),
                    round(min(1.0, x1 / pw), 4),
                    round(min(1.0, y1 / ph), 4),
                ],
                "conf": 1.0,
            }
        )
        ymid = (y0 + y1) / 2.0
        placed = False
        for _idx, (ry, items) in enumerate(row_groups):
            if abs(ry - ymid) <= 4.5:
                items.append((x0, x1, txt))
                placed = True
                break
        if not placed:
            row_groups.append((ymid, [(x0, x1, txt)]))

    row_groups.sort(key=lambda r: r[0])
    lines: list[str] = []
    for _, items in row_groups:
        ordered = sorted(items, key=lambda x: x[0])
        parts: list[str] = []
        prev_x1: float | None = None
        for wx0, wx1, wtxt in ordered:
            if prev_x1 is not None and (wx0 - prev_x1) > 28.0:
                parts.append("  ")
            parts.append(wtxt)
            prev_x1 = wx1
        lines.append(" ".join(parts).replace("    ", "   "))
    return "\n".join(lines), word_boxes


def ingest_document_bytes(
    content: bytes,
    filename: str,
    settings: Settings | None = None,
    persist_files: bool = True,
    document_id: str | None = None,
) -> IngestedDocument:
    """Validate, hash, render, normalize orientation, and extract text/boxes from PDF/PNG/JPEG bytes."""
    cfg = settings or get_settings()
    safe_name = sanitize_filename(filename)

    if not content:
        raise IngestionError("Uploaded file is empty.")

    max_bytes = cfg.max_file_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise IngestionError(f"File exceeds maximum allowed size of {cfg.max_file_size_mb} MB.")

    mime_type = detect_verified_mime_type(content)
    if mime_type is None:
        raise IngestionError("Unsupported or invalid file signature. Only PDF, PNG, and JPEG files are accepted.")

    sha256 = hashlib.sha256(content).hexdigest()
    doc_id = document_id or str(uuid.uuid4())
    ext_map = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg"}

    stored_path: Path | None = None
    pages_dir: Path | None = None
    if persist_files:
        uploads_dir = cfg.storage_path / "uploads"
        pages_dir = cfg.storage_path / "pages" / doc_id
        uploads_dir.mkdir(parents=True, exist_ok=True)
        pages_dir.mkdir(parents=True, exist_ok=True)
        stored_path = uploads_dir / f"{doc_id}{ext_map[mime_type]}"
        stored_path.write_bytes(content)

    tesseract_ready = _configure_tesseract(cfg)
    ingested_pages: list[IngestedPage] = []

    if mime_type == "application/pdf":
        try:
            pdf_doc = pymupdf.open(stream=content, filetype="pdf")
        except Exception as exc:
            raise IngestionError(f"Corrupted or unreadable PDF document: {exc}") from exc

        try:
            if pdf_doc.page_count == 0:
                raise IngestionError("PDF contains zero pages.")
            if pdf_doc.page_count > cfg.max_pages:
                raise IngestionError(
                    f"PDF has {pdf_doc.page_count} pages, exceeding the limit of {cfg.max_pages} pages."
                )

            for p_idx in range(pdf_doc.page_count):
                page = pdf_doc[p_idx]
                pix = page.get_pixmap(dpi=180, alpha=False)
                pil_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

                embedded_text, embedded_boxes = _extract_pdf_embedded_words(page)
                if len(embedded_text.strip()) >= 40:
                    ocr_used = False
                    ocr_conf: float | None = None
                    rotation_applied = 0
                    raw_text = embedded_text
                    word_boxes = embedded_boxes
                    final_img = pil_img
                else:
                    ocr_used = True
                    if not tesseract_ready:
                        final_img = pil_img
                        rotation_applied = 0
                        raw_text = embedded_text
                        word_boxes = embedded_boxes
                        ocr_conf = 0.0
                    else:
                        final_img, rotation_applied, raw_text, word_boxes, ocr_conf = (
                            _ocr_with_orientation_normalization(pil_img)
                        )

                img_path: Path | None = None
                if pages_dir is not None:
                    img_path = pages_dir / f"page_{p_idx + 1}.png"
                    final_img.save(img_path, format="PNG")

                ingested_pages.append(
                    IngestedPage(
                        page_number=p_idx + 1,
                        image_path=img_path,
                        width=final_img.width,
                        height=final_img.height,
                        rotation_applied=rotation_applied,
                        ocr_used=ocr_used,
                        ocr_confidence=ocr_conf,
                        raw_text=raw_text,
                        word_boxes=word_boxes,
                    )
                )
        finally:
            pdf_doc.close()
    else:
        # PNG or JPEG image
        try:
            pil_img = Image.open(io.BytesIO(content))
            pil_img = ImageOps.exif_transpose(pil_img).convert("RGB")
        except Exception as exc:
            raise IngestionError(f"Corrupted or unreadable image file: {exc}") from exc

        if tesseract_ready:
            final_img, rotation_applied, raw_text, word_boxes, ocr_conf = (
                _ocr_with_orientation_normalization(pil_img)
            )
        else:
            final_img = pil_img
            rotation_applied = 0
            raw_text = ""
            word_boxes = []
            ocr_conf = 0.0

        img_path = None
        if pages_dir is not None:
            img_path = pages_dir / "page_1.png"
            final_img.save(img_path, format="PNG")

        ingested_pages.append(
            IngestedPage(
                page_number=1,
                image_path=img_path,
                width=final_img.width,
                height=final_img.height,
                rotation_applied=rotation_applied,
                ocr_used=True,
                ocr_confidence=ocr_conf,
                raw_text=raw_text,
                word_boxes=word_boxes,
            )
        )

    return IngestedDocument(
        document_id=doc_id,
        filename=safe_name,
        stored_path=stored_path,
        mime_type=mime_type,
        file_size_bytes=len(content),
        sha256=sha256,
        page_count=len(ingested_pages),
        raw_bytes=content,
        pages=ingested_pages,
    )
