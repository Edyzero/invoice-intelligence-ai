"""Explicitly labeled fixture provider for deterministic automated testing ONLY.

Never used for AI evaluation benchmarks or reported as real model performance.
"""

from __future__ import annotations

import time
from typing import Any

from app.core.config import Settings, get_settings
from app.pipeline.ingestion import IngestedDocument
from app.providers.base import (
    ExtractionProvider,
    ProviderParseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RawExtractionResult,
)
from app.schemas.invoice import ExtractedInvoiceSchema, ProviderStatusResponse


class FixtureProvider(ExtractionProvider):
    name = "fixture"
    display_name = "Fixture Mode (Automated Testing Only — Not AI)"
    mode = "fixture"
    cloud_service = False

    def __init__(
        self,
        settings: Settings | None = None,
        canned_payload: dict[str, Any] | None = None,
        failure_mode: str | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.canned_payload = canned_payload
        self.failure_mode = failure_mode

    def get_status(self) -> ProviderStatusResponse:
        enabled = bool(self.settings.enable_fixture_provider)
        return ProviderStatusResponse(
            name=self.name,
            display_name=self.display_name,
            mode=self.mode,
            model_identifier="fixture-test-double-v1",
            available=enabled,
            cloud_service=False,
            reason=(
                "Enabled for automated test execution only. Not real AI inference."
                if enabled
                else "Disabled outside automated tests (ENABLE_FIXTURE_PROVIDER=false)."
            ),
            privacy_note="Static test double — returns canned data for CI/unit testing only.",
        )

    def extract(self, ingested: IngestedDocument, timeout_s: float = 45.0) -> RawExtractionResult:
        if not self.settings.enable_fixture_provider and self.canned_payload is None and self.failure_mode is None:
            raise ProviderUnavailableError("Fixture provider is disabled (ENABLE_FIXTURE_PROVIDER=false).")

        if self.failure_mode == "timeout":
            raise ProviderTimeoutError("Simulated provider timeout (fixture mode).")
        if self.failure_mode == "invalid_json":
            raise ProviderParseError("Simulated malformed JSON response (fixture mode).")
        if self.failure_mode == "unavailable":
            raise ProviderUnavailableError("Simulated provider unavailability (fixture mode).")

        t0 = time.perf_counter()
        payload = self.canned_payload or {
            "invoice_number": "INV-FIXTURE-0001",
            "vendor_name": "Northstar Industrial Supply Co.",
            "vendor_id": "VND-1001",
            "invoice_date": "2026-02-15",
            "due_date": "2026-03-17",
            "po_number": "PO-2026-0001",
            "currency": "USD",
            "subtotal": "500.00",
            "tax": "40.00",
            "discounts": "0.00",
            "total": "540.00",
            "line_items": [
                {
                    "description": "Industrial Pressure Sensor Assembly",
                    "quantity": "2",
                    "unit_price": "250.00",
                    "line_total": "500.00",
                }
            ],
        }
        extracted = ExtractedInvoiceSchema.model_validate(payload)
        return RawExtractionResult(
            extracted=extracted,
            raw_output={"fixture_mode": True, "warning": "NOT_REAL_AI_INFERENCE", "payload": payload},
            provider_name=self.name,
            model_identifier="fixture-test-double-v1",
            latency_ms=int((time.perf_counter() - t0) * 1000),
            prompt_tokens=0,
            completion_tokens=0,
            estimated_cost_usd=0.0,
        )
