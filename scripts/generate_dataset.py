"""CLI script to regenerate the complete synthetic dataset, sample pack, and frozen manifests.

Usage (from repository root):
    backend/.venv/Scripts/python scripts/generate_dataset.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.dataset.generator import generate_full_dataset  # noqa: E402


def main() -> None:
    summary = generate_full_dataset(REPO_ROOT)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
