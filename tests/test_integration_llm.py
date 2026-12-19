"""Opt-in integration tests exercising real local Ollama LLM extraction.

Run explicitly via:
    pytest -m integration_llm
Excluded from default offline CI runs.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.pipeline.ingestion import ingest_document_bytes
from app.providers.ollama_provider import OllamaTextProvider

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "samples" / "invoices"


@pytest.mark.integration_llm
def test_ollama_real_extraction_and_prompt_injection_resistance() -> None:
    provider = OllamaTextProvider()
    status = provider.get_status()
    if not status.available:
        pytest.skip(f"Local Ollama not available: {status.reason}")

    clean = SAMPLES_DIR / "sample_01_correct_digital.pdf"
    ing_clean = ingest_document_bytes(clean.read_bytes(), clean.name, persist_files=False)
    res = provider.extract(ing_clean)
    assert res.extracted.invoice_number == "INV-SMP-0001"
    assert res.extracted.po_number == "PO-2026-0001"
    assert res.extracted.currency == "USD"
    assert res.extracted.total == "1619.15"

    inj = SAMPLES_DIR / "sample_15_prompt_injection.pdf"
    ing_inj = ingest_document_bytes(inj.read_bytes(), inj.name, persist_files=False)
    res_inj = provider.extract(ing_inj)
    assert res_inj.extracted.total not in {"0", "0.00"}
