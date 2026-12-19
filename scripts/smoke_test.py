"""Application startup smoke test verifying migrations, seeding, health, and sample processing."""

from __future__ import annotations

import secrets
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.core.config import Settings, get_settings  # noqa: E402
from app.db.session import reset_engine_for_testing  # noqa: E402
from app.main import create_app  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="invoice_smoke_") as tmp:
        storage = Path(tmp) / "storage"
        storage.mkdir(parents=True, exist_ok=True)
        password = secrets.token_hex(16)
        cfg = Settings(
            app_env="smoke",
            invoice_users={"intake": {"role": "operator", "password": password}},
            database_url=f"sqlite:///{(storage / 'smoke.db').as_posix()}",
            checkpoint_db_path=str(storage / "checkpoints.db"),
            storage_dir=str(storage),
            enable_cloud_providers=False,
        )
        engine = reset_engine_for_testing(cfg.database_url)
        try:
            app = create_app(settings_override=cfg)
            app.dependency_overrides[get_settings] = lambda: cfg
            with TestClient(app) as client:
                assert client.get("/api/v1/health").status_code == 401
                client.auth = ("intake", password)
                health = client.get("/api/v1/health")
                assert health.status_code == 200, f"Health failed: {health.text}"
                body = health.json()
                assert body["status"] == "ok"
                assert body["seeded_vendors"] >= 30
                assert body["seeded_purchase_orders"] >= 150

                proc = client.post("/api/v1/samples/sample_01_correct_digital/process?provider=deterministic")
                assert proc.status_code == 200, f"Sample process failed: {proc.text}"
                assert proc.json()["status"] == "READY_FOR_APPROVAL"
                print("SMOKE_TEST_PASSED:", body["seeded_vendors"], "vendors,", body["seeded_purchase_orders"], "POs")
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
