"""Run the reproducible frozen evaluation benchmark and generate all reports in reports/.

Usage:
    backend/.venv/Scripts/python scripts/run_evaluation.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "backend"))

from evaluation.runner import run_full_evaluation  # noqa: E402


def main() -> None:
    report = run_full_evaluation(REPO_ROOT)
    summary = {
        "total_eval_documents": report["total_eval_documents"],
        "manifest_sha256": report["manifest_sha256"],
        "deterministic_rules_on_ground_truth": report["deterministic_rules_on_ground_truth"],
        "providers": {
            k: {
                "status": v["status"],
                "model_identifier": v.get("model_identifier"),
                "extraction_metrics": v.get("extraction_metrics"),
                "operational_metrics": v.get("operational_metrics"),
            }
            for k, v in report["providers"].items()
        },
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
