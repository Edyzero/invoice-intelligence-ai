"""Persistent FIFO inbox for a single API worker and a single background consumer."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.core.logging import get_logger
from app.db.models import UploadJob
from app.services.document_service import process_uploaded_document

logger = get_logger(__name__)


class Inbox:
    def __init__(self, factory: sessionmaker[Session], settings: Settings):
        self.factory = factory
        self.settings = settings
        self.pending = asyncio.Event()
        self.stopping = False

    def process_next(self) -> bool:
        with self.factory() as db:
            job = db.scalar(
                select(UploadJob)
                .where(UploadJob.status == "QUEUED")
                .order_by(UploadJob.created_at, UploadJob.id)
                .limit(1)
            )
            if job is None:
                return False
            job.status = "RUNNING"
            db.commit()
            try:
                detail = process_uploaded_document(
                    db,
                    job.payload or b"",
                    job.filename,
                    job.provider,
                    settings=self.settings,
                    idempotency_key=f"inbox:{job.id}",
                    actor=job.actor,
                )
                job.document_id = detail.id
                job.status = "DONE" if detail.status != "FAILED" else "FAILED"
            except Exception as exc:
                db.rollback()
                job.status = "FAILED"
                job.error = "Processing failed. Check the provider, file type and page count."
                logger.warning(
                    "Invoice job failed",
                    extra={"structured": {"id": job.id, "error_type": type(exc).__name__}},
                )
            job.payload = None
            db.commit()
            return True

    async def run(self) -> None:
        while not self.stopping:
            self.pending.clear()
            if not await asyncio.to_thread(self.process_next):
                await self.pending.wait()

    @asynccontextmanager
    async def consume(self) -> AsyncIterator[None]:
        # Reuse the document processing idempotency key if interrupted between commits.
        with self.factory.begin() as db:
            db.execute(update(UploadJob).where(UploadJob.status == "RUNNING").values(status="QUEUED"))
        task = asyncio.create_task(self.run())
        try:
            yield
        finally:
            self.stopping = True
            self.pending.set()
            await task
