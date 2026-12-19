"""Tests for Stage 1 document ingestion, magic-byte validation, limits, and OCR orientation."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest
from app.core.config import Settings
from app.core.security import detect_verified_mime_type, safe_resolve_under, sanitize_filename
from app.pipeline.ingestion import IngestionError, ingest_document_bytes, is_tesseract_available

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "samples" / "invoices"

requires_tesseract = pytest.mark.skipif(
    not is_tesseract_available(),
    reason="Tesseract is not on PATH. CI installs it and runs these tests.",
)


def test_magic_byte_validation_rejects_spoofed_extension(test_settings: Settings) -> None:
    fake_pdf = b"This is plain text pretending to be a PDF"
    assert detect_verified_mime_type(fake_pdf) is None
    with pytest.raises(IngestionError, match="Unsupported or invalid file signature"):
        ingest_document_bytes(fake_pdf, "spoofed.pdf", settings=test_settings, persist_files=False)


def test_ingestion_enforces_file_size_limit(test_settings: Settings) -> None:
    tight = test_settings.model_copy(update={"max_file_size_mb": 1})
    oversized = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 100))
    with pytest.raises(IngestionError, match="exceeds maximum allowed size"):
        ingest_document_bytes(oversized, "huge.pdf", settings=tight, persist_files=False)


def test_ingestion_enforces_page_limit(test_settings: Settings) -> None:
    tight = test_settings.model_copy(update={"max_pages": 2})
    doc = pymupdf.open()
    for _ in range(4):
        p = doc.new_page()
        p.insert_text((72, 72), "Sample page content for page limit testing")
    pdf_bytes = doc.tobytes()
    doc.close()
    with pytest.raises(IngestionError, match="exceeding the limit of 2 pages"):
        ingest_document_bytes(pdf_bytes, "too_many_pages.pdf", settings=tight, persist_files=False)


def test_digital_pdf_ingestion_extracts_embedded_text_and_boxes(test_settings: Settings) -> None:
    sample = SAMPLES_DIR / "sample_01_correct_digital.pdf"
    ing = ingest_document_bytes(sample.read_bytes(), sample.name, settings=test_settings, persist_files=True)
    assert ing.mime_type == "application/pdf"
    assert ing.page_count == 1
    assert ing.ocr_used is False
    assert len(ing.sha256) == 64
    assert "INV-SMP-0001" in ing.full_text
    assert len(ing.pages[0].word_boxes) > 20
    assert ing.stored_path is not None and ing.stored_path.exists()
    assert ing.pages[0].image_path is not None and ing.pages[0].image_path.exists()


@requires_tesseract
def test_scanned_png_runs_tesseract_ocr(test_settings: Settings) -> None:
    sample = SAMPLES_DIR / "sample_05_scanned_png.png"
    ing = ingest_document_bytes(sample.read_bytes(), sample.name, settings=test_settings, persist_files=False)
    assert ing.mime_type == "image/png"
    assert ing.ocr_used is True
    assert (ing.avg_ocr_confidence or 0) > 50.0
    assert "PO-2026-0004" in ing.full_text


@requires_tesseract
def test_rotated_degraded_jpg_normalizes_orientation(test_settings: Settings) -> None:
    sample = SAMPLES_DIR / "sample_06_rotated_degraded_jpg.jpg"
    ing = ingest_document_bytes(sample.read_bytes(), sample.name, settings=test_settings, persist_files=False)
    assert ing.mime_type == "image/jpeg"
    assert ing.ocr_used is True
    assert ing.pages[0].rotation_applied == 90
    assert "PO-2026-0005" in ing.full_text


def test_path_traversal_and_filename_sanitization(tmp_path: Path) -> None:
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    with pytest.raises(PermissionError):
        safe_resolve_under(tmp_path, tmp_path / ".." / "outside.txt")
