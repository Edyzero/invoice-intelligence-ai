"""Compare both policies on re-rendered evaluation cases and preserve the original v1 reports."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import httpx
import pytesseract

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT)]

from app.core.config import Settings  # noqa: E402
from app.dataset.generator import generate_full_dataset  # noqa: E402
from app.pipeline.ingestion import ingest_document_bytes  # noqa: E402
from evaluation.runner import evaluate_provider_on_eval_split, verify_frozen_manifest  # noqa: E402


def main():
    settings = Settings()
    models = httpx.get(f"{settings.ollama_base_url}/api/tags").json()["models"]
    model = next(m for m in models if m["name"] == settings.ollama_model)
    manifest = verify_frozen_manifest(ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        generate_full_dataset(root)
        generated = verify_frozen_manifest(root)
        docs = generated["documents"]
        byte_drift = []
        for original, current in zip(manifest["documents"], docs, strict=True):
            if original | {"sha256": current["sha256"]} != current:
                raise ValueError("Generated case differs from frozen task: " + current["doc_id"])
            if original["sha256"] != current["sha256"]:
                byte_drift.append(current["doc_id"])
        print("Re-rendered document hash differences", len(byte_drift), flush=True)
        ingested = {}
        t = perf_counter()
        for d in docs:
            path = root / d["file_path"]
            content = path.read_bytes()
            if hashlib.sha256(content).hexdigest() != d["sha256"]:
                raise ValueError(d["doc_id"])
            ingested[d["doc_id"]] = ingest_document_bytes(
                content, path.name, settings=settings, persist_files=False
            )
        elapsed = perf_counter() - t
        ocr = sum(ing.ocr_used for ing in ingested.values())
        if len(docs) != 100 or ocr != 25:
            raise RuntimeError(f"Expected 100 documents including 25 OCR, got {len(docs)}, {ocr}")
        report = {
            "manifest": generated["manifest_sha256"],
            "original": manifest["manifest_sha256"],
            "byte_drift": byte_drift,
            "ocr_count": ocr,
            "tesseract": str(pytesseract.get_tesseract_version()),
            "ingest_seconds": elapsed,
            "model_sha": model["digest"],
            "providers": {},
        }
        for key in ("deterministic", "hybrid"):
            rows = []
            r = evaluate_provider_on_eval_split(key, docs, ingested, root, settings, observations=rows)
            if r.get("evaluated_count") != 100:
                raise RuntimeError(r.get("reason") or r.get("failures"))
            report["providers"][key] = dict(r, observations=rows)
        (ROOT / "reports/hybrid.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()
