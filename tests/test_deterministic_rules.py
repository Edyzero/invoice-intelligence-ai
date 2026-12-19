"""Regression tests for the rule-based extractor, using committed sample invoices."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core.config import Settings
from app.pipeline.ingestion import ingest_document_bytes
from app.providers.deterministic import DeterministicOCRProvider
from app.workflow.graph import run_invoice_workflow
from sqlalchemy.orm import Session

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "samples" / "invoices"


@pytest.mark.parametrize(
    ("filename", "invoice_number", "vendor_name"),
    [
        # "INVOICE   Nordic Fiber Optics" must not be read as label "Invoice No" + value "rdic".
        ("sample_02_incorrect_total.pdf", "INV-SMP-0002", "Nordic Fiber Optics AB (Fictional)"),
        # "Goods / Services Description" is a table header, not a supplier.
        ("sample_10_unit_price_discrepancy.pdf", "INV-SMP-0009", "Clearwater Laboratory Supplies"),
        ("sample_11_currency_mismatch.pdf", "INV-SMP-0010", "Cedarbrook Logistics LLC"),
        # Layouts that already worked must keep working.
        ("sample_01_correct_digital.pdf", "INV-SMP-0001", "Northstar Industrial Supply Co."),
        ("sample_15_prompt_injection.pdf", "INV-SMP-0014", "Thames Valley IT Consulting Ltd."),
        ("sample_14_missing_invoice_number.pdf", None, "Harborview Data Cabling LLC"),
    ],
)
def test_header_fields_on_committed_samples(
    filename: str, invoice_number: str | None, vendor_name: str, test_settings: Settings
) -> None:
    sample = SAMPLES_DIR / filename
    ingested = ingest_document_bytes(sample.read_bytes(), sample.name, settings=test_settings, persist_files=False)
    extracted = DeterministicOCRProvider().extract(ingested).extracted
    assert extracted.invoice_number == invoice_number
    assert extracted.vendor_name == vendor_name


def test_sidebar_values_do_not_leak_into_line_items(test_settings: Settings) -> None:
    """A sidebar value on the same row as a table line must not join, or drop, that line item."""
    sample = SAMPLES_DIR / "sample_02_incorrect_total.pdf"
    ingested = ingest_document_bytes(sample.read_bytes(), sample.name, settings=test_settings, persist_files=False)
    items = DeterministicOCRProvider().extract(ingested).extracted.line_items
    assert [item.description for item in items] == [
        "Pneumatic Solenoid Control Valve 24V",
        "Precision Digital Torque Wrench 3/8-in",
        "Encrypted Hardware Security Key (5-Pack)",
        "Corrugated Shipping Cartons Heavy Duty (Pack",
        "Rackmount Uninterruptible Power Supply 2U",
    ]


@pytest.mark.parametrize(
    ("filename", "expected_codes"),
    [
        ("sample_02_incorrect_total.pdf", {"TOTAL_CALCULATION_MISMATCH"}),
        ("sample_15_prompt_injection.pdf", {"PROMPT_INJECTION_DETECTED", "TOTAL_CALCULATION_MISMATCH"}),
    ],
)
def test_sidebar_samples_raise_only_the_expected_exceptions(
    filename: str, expected_codes: set[str], db_session: Session, test_settings: Settings
) -> None:
    sample = SAMPLES_DIR / filename
    state, _ = run_invoice_workflow(
        document_id=f"rules-{sample.stem}",
        filename=sample.name,
        provider_name="deterministic",
        db=db_session,
        settings=test_settings,
        raw_bytes=sample.read_bytes(),
        persist_files=False,
        use_sqlite_checkpoint=False,
    )
    assert {e["code"] for e in state["validation_result"]["exceptions"]} == expected_codes
