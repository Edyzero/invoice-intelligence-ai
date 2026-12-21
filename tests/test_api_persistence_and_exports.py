"""End-to-end API, human review, persistence, CSV formula neutralization, and leakage tests."""

from __future__ import annotations

import json
from pathlib import Path

from app.core.config import Settings
from app.core.security import sanitize_csv_cell
from app.dataset.generator import verify_no_split_leakage
from app.db.models import Document
from app.db.session import get_session_factory, reset_engine_for_testing
from evaluation.runner import verify_frozen_manifest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
SAMPLES_DIR = REPO_ROOT / "data" / "samples" / "invoices"


def test_full_api_lifecycle_review_and_exports(api_client: TestClient) -> None:
    # 1. Health & Providers
    h = api_client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["seeded_vendors"] == 30
    assert h.json()["seeded_purchase_orders"] == 150

    # 2. Upload clean sample via multipart upload
    clean_file = SAMPLES_DIR / "sample_01_correct_digital.pdf"
    up = api_client.post(
        "/api/v1/documents/upload",
        data={"provider": "deterministic"},
        files=[("files", (clean_file.name, clean_file.read_bytes(), "application/pdf"))],
    )
    assert up.status_code == 200
    doc_id = up.json()["documents"][0]["id"]
    assert up.json()["documents"][0]["status"] == "READY_FOR_APPROVAL"

    # 3. Rendered page image serves PNG cleanly
    img = api_client.get(f"/api/v1/documents/{doc_id}/pages/1/image")
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/png"

    # 4. Upload exact duplicate -> flagged as duplicate
    dup_up = api_client.post(
        "/api/v1/documents/upload",
        data={"provider": "deterministic"},
        files=[("files", ("dup_copy.pdf", clean_file.read_bytes(), "application/pdf"))],
    )
    assert dup_up.status_code == 200
    dup_doc = dup_up.json()["documents"][0]
    assert dup_doc["status"] == "NEEDS_HUMAN_REVIEW"
    assert any(e["code"] == "EXACT_DUPLICATE" for e in dup_doc["validation"]["exceptions"])

    # 5. Process missing PO sample -> edit PO field -> verify revision v2 & re-validation
    miss_po = api_client.post("/api/v1/samples/sample_07_missing_po/process?provider=deterministic")
    assert miss_po.status_code == 200
    miss_doc = miss_po.json()
    assert any(e["code"] == "MISSING_PURCHASE_ORDER" for e in miss_doc["validation"]["exceptions"])

    edited = dict(miss_doc["extracted_data"])
    edited["po_number"] = "PO-2026-0006"
    patch_res = api_client.patch(
        f"/api/v1/documents/{miss_doc['id']}/fields",
        json={"reviewer_name": "QA Tester", "notes": "Added verified PO", "extracted_data": edited},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["revision"] == 2
    assert patch_res.json()["extracted_data"]["po_number"] == "PO-2026-0006"

    # 6. Human approval & rejection decisions
    app_res = api_client.post(
        f"/api/v1/documents/{doc_id}/review",
        json={"action": "APPROVED", "reviewer_name": "QA Tester", "notes": "Simulated approval"},
    )
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "APPROVED"

    rej_res = api_client.post(
        f"/api/v1/documents/{dup_doc['id']}/review",
        json={"action": "REJECTED", "reviewer_name": "QA Tester", "notes": "=CMD|' /C calc'!A0"},
    )
    assert rej_res.status_code == 200
    assert rej_res.json()["status"] == "REJECTED"

    # 7. Dashboard reflects dynamic DB counts
    dash = api_client.get("/api/v1/dashboard").json()
    assert dash["total_documents"] == 3
    assert dash["duplicate_detections"] >= 1
    assert dash["status_breakdown"]["APPROVED"] == 1
    assert dash["status_breakdown"]["REJECTED"] == 1

    # 8. Audit trail captures processing, correction, approval, and rejection
    audit = api_client.get("/api/v1/audit").json()
    event_types = {e["event_type"] for e in audit["items"]}
    assert {"DOCUMENT_PROCESSED", "FIELDS_CORRECTED", "REVIEW_APPROVED", "REVIEW_REJECTED"} <= event_types

    # 9. Verify that CSV exports escape formula prefixes in review notes.
    csv_res = api_client.get("/api/v1/exports/csv?status=ALL")
    assert csv_res.status_code == 200
    assert "'=CMD|" in csv_res.text

    # 10. JSON export returns structured records
    json_res = api_client.get("/api/v1/exports/json?status=REVIEWED")
    assert json_res.status_code == 200
    assert json_res.json()["count"] == 2
    assert json_res.json()["simulated_data_only"] is True


def test_csv_formula_injection_sanitizer() -> None:
    assert sanitize_csv_cell("=SUM(A1:A10)") == "'=SUM(A1:A10)"
    assert sanitize_csv_cell("+1+1") == "'+1+1"
    assert sanitize_csv_cell("-2+3") == "'-2+3"
    assert sanitize_csv_cell("@HYPERLINK(1)") == "'@HYPERLINK(1)"
    assert sanitize_csv_cell("Normal Vendor LLC") == "Normal Vendor LLC"


def test_database_persistence_across_engine_restart(test_settings: Settings) -> None:
    engine1 = reset_engine_for_testing(test_settings.database_url)
    with get_session_factory()() as db:
        db.add(
            Document(
                id="persist-check-1",
                filename="persist.pdf",
                stored_path="",
                mime_type="application/pdf",
                file_size_bytes=50,
                page_count=1,
                sha256="a" * 64,
                status="APPROVED",
                provider_used="deterministic",
                model_identifier="deterministic-rules-v1",
                workflow_trace_json=[],
            )
        )
        db.commit()
    engine1.dispose()

    # Re-open fresh engine pointing to the same SQLite DB
    engine2 = reset_engine_for_testing(test_settings.database_url)
    with get_session_factory()() as db:
        loaded = db.get(Document, "persist-check-1")
        assert loaded is not None
        assert loaded.status == "APPROVED"
    engine2.dispose()


def test_frozen_eval_manifest_integrity_and_zero_split_leakage() -> None:
    eval_manifest = verify_frozen_manifest(REPO_ROOT)
    dev_manifest = json.loads((REPO_ROOT / "data" / "manifests" / "dev_manifest.json").read_text(encoding="utf-8"))
    sample_manifest = json.loads((REPO_ROOT / "data" / "samples" / "sample_manifest.json").read_text(encoding="utf-8"))

    leakage = verify_no_split_leakage(
        dev_entries=dev_manifest["documents"],
        eval_entries=eval_manifest["documents"],
        sample_entries=sample_manifest["samples"],
    )
    assert leakage["passed"] is True
    assert leakage["hash_overlap_count"] == 0
    assert leakage["invoice_number_overlap_count"] == 0
    assert leakage["po_number_overlap_count"] == 0
    assert leakage["eval_only_vendor_in_dev_count"] == 0
    assert leakage["eval_only_layout_in_dev_count"] == 0
    assert leakage["sample_eval_hash_overlap_count"] == 0
