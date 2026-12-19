"""Seed fictional vendors and purchase orders into the configured database."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.db.seed import seed_reference_data  # noqa: E402
from app.db.session import get_session_factory, init_db  # noqa: E402


def main() -> None:
    init_db()
    factory = get_session_factory()
    with factory() as db:
        result = seed_reference_data(db, repo_root=REPO_ROOT)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
