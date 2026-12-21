"""Tests for 8-node LangGraph workflow transitions, retries, timeouts, invalid JSON, and provider safety."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.core.config import Settings
from app.providers.base import ProviderUnavailableError
from app.providers.fixture_provider import FixtureProvider
from app.providers.gemini_provider import GeminiMultimodalProvider
from app.providers.ollama_provider import OllamaTextProvider
from app.providers.registry import resolve_provider
from app.workflow.graph import run_invoice_workflow
from sqlalchemy.orm import Session

SAMPLES_DIR = Path(__file__).resolve().parent.parent / "data" / "samples" / "invoices"


def test_clean_invoice_workflow_never_auto_approves(
    db_session: Session, test_settings: Settings
) -> None:
    sample = SAMPLES_DIR / "sample_01_correct_digital.pdf"
    state, ing = run_invoice_workflow(
        document_id="wf-clean-1",
        filename=sample.name,
        provider_name="deterministic",
        db=db_session,
        settings=test_settings,
        raw_bytes=sample.read_bytes(),
        persist_files=False,
        use_sqlite_checkpoint=True,
    )
    assert ing is not None
    assert state["extraction_succeeded"] is True
    assert state["final_status"] == "READY_FOR_APPROVAL"
    assert state["final_status"] != "APPROVED"  # A clean workflow result still requires a reviewer.
    nodes = [step["node"] for step in state["trace"]]
    assert nodes == [
        "INGEST",
        "EXTRACT",
        "VALIDATE",
        "MATCH_PURCHASE_ORDER",
        "CHECK_DUPLICATES",
        "ASSESS_EXCEPTIONS",
        "FINALIZE",
    ]
    assert test_settings.checkpoint_path.exists()


def test_discrepant_invoice_routes_through_human_review_node(
    db_session: Session, test_settings: Settings
) -> None:
    sample = SAMPLES_DIR / "sample_02_incorrect_total.pdf"
    state, _ = run_invoice_workflow(
        document_id="wf-bad-total-1",
        filename=sample.name,
        provider_name="deterministic",
        db=db_session,
        settings=test_settings,
        raw_bytes=sample.read_bytes(),
        persist_files=False,
        use_sqlite_checkpoint=False,
    )
    assert state["final_status"] == "NEEDS_HUMAN_REVIEW"
    nodes = [step["node"] for step in state["trace"]]
    assert "HUMAN_REVIEW" in nodes
    assert nodes[-1] == "FINALIZE"
    exc_codes = {e["code"] for e in state["validation_result"]["exceptions"]}
    assert "TOTAL_CALCULATION_MISMATCH" in exc_codes


def test_invalid_model_json_exhausts_bounded_retries_and_fails_cleanly(
    db_session: Session, test_settings: Settings
) -> None:
    sample = SAMPLES_DIR / "sample_01_correct_digital.pdf"
    bad_provider = FixtureProvider(settings=test_settings, failure_mode="invalid_json")
    state, _ = run_invoice_workflow(
        document_id="wf-invalid-json",
        filename=sample.name,
        provider_name="fixture",
        db=db_session,
        settings=test_settings,
        raw_bytes=sample.read_bytes(),
        provider_override=bad_provider,
        persist_files=False,
        use_sqlite_checkpoint=False,
        max_retries=2,
    )
    assert state["extraction_succeeded"] is False
    assert state["extraction_attempts"] == 3  # 1 initial + 2 bounded retries
    assert state["final_status"] == "FAILED"
    assert "malformed JSON" in (state["error_message"] or "")


def test_provider_timeout_honors_bounded_retry_limit(
    db_session: Session, test_settings: Settings
) -> None:
    sample = SAMPLES_DIR / "sample_01_correct_digital.pdf"
    timeout_provider = FixtureProvider(settings=test_settings, failure_mode="timeout")
    state, _ = run_invoice_workflow(
        document_id="wf-timeout",
        filename=sample.name,
        provider_name="fixture",
        db=db_session,
        settings=test_settings,
        raw_bytes=sample.read_bytes(),
        provider_override=timeout_provider,
        persist_files=False,
        use_sqlite_checkpoint=False,
        max_retries=1,
    )
    assert state["extraction_succeeded"] is False
    assert state["extraction_attempts"] == 2
    assert state["final_status"] == "FAILED"
    assert "timeout" in (state["error_message"] or "").lower()


def test_cloud_gemini_is_blocked_without_explicit_opt_in(test_settings: Settings) -> None:
    gemini = GeminiMultimodalProvider(test_settings)
    status = gemini.get_status()
    assert status.available is False
    assert status.cloud_service is True
    with pytest.raises(ProviderUnavailableError):
        resolve_provider("gemini", test_settings)


def test_ollama_reports_unavailable_cleanly_when_server_unreachable(test_settings: Settings) -> None:
    offline_cfg = test_settings.model_copy(update={"ollama_base_url": "http://127.0.0.1:19999"})
    ollama = OllamaTextProvider(offline_cfg)
    status = ollama.get_status()
    assert status.available is False
    assert status.mode == "text_llm"
    assert "unreachable" in status.reason.lower()
