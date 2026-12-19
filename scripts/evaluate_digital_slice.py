"""Benchmark the rule-based extractor on the 75 digital PDFs in the eval split.

This slice needs no OCR engine, model or API key, so anyone can reproduce it in seconds.
Generate the dataset first (see docs/data-generation.md), then run from the repository root:

    backend/.venv/bin/python scripts/evaluate_digital_slice.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.pipeline.ingestion import ingest_document_bytes  # noqa: E402
from evaluation.runner import evaluate_provider_on_eval_split, verify_frozen_manifest  # noqa: E402


def main() -> None:
    settings = get_settings()
    manifest = verify_frozen_manifest(REPO_ROOT)
    docs = [d for d in manifest["documents"] if d["document_format"] == "digital_pdf"]
    ingested = {}
    for doc in docs:
        path = REPO_ROOT / doc["file_path"]
        if not path.exists():
            sys.exit(f"Missing {path.relative_to(REPO_ROOT)}. Run scripts/generate_dataset.py first.")
        ingested[doc["doc_id"]] = ingest_document_bytes(
            path.read_bytes(), path.name, settings=settings, persist_files=False
        )
    result = evaluate_provider_on_eval_split("deterministic", docs, ingested, REPO_ROOT, settings)
    print(
        json.dumps(
            {
                "model_identifier": result["model_identifier"],
                "documents": len(docs),
                **result["extraction_metrics"],
                **result["deterministic_workflow_metrics"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
