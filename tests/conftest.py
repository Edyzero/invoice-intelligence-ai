"""Shared pytest fixtures with isolated SQLite DB, temporary storage, and seeded reference data."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from app.core.config import Settings
from app.db.seed import seed_reference_data
from app.db.session import get_session_factory, reset_engine_for_testing
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    db_file = storage_dir / "test_invoice.db"
    cp_file = storage_dir / "test_checkpoints.db"
    return Settings(
        app_env="testing",
        database_url=f"sqlite:///{db_file.as_posix()}",
        checkpoint_db_path=str(cp_file),
        storage_dir=str(storage_dir),
        enable_cloud_providers=False,
        gemini_api_key="",
        enable_fixture_provider=True,
        rate_limit_per_minute=2000,
    )


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    engine = reset_engine_for_testing(test_settings.database_url)
    factory = get_session_factory()
    with factory() as db:
        seed_reference_data(db, repo_root=REPO_ROOT)
        yield db
    engine.dispose()


@pytest.fixture()
def api_client(test_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    import app.core.config as cfg_mod

    orig_get_settings = cfg_mod.get_settings
    orig_get_settings.cache_clear()
    monkeypatch.setattr(cfg_mod, "get_settings", lambda: test_settings)
    import app.api.routes as routes_mod

    monkeypatch.setattr(routes_mod, "get_settings", lambda: test_settings)

    engine = reset_engine_for_testing(test_settings.database_url)
    app = create_app(settings_override=test_settings)
    with TestClient(app) as client:
        yield client
    engine.dispose()
    orig_get_settings.cache_clear()
