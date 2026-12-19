"""Rules first. The optional local extractor can supply missing, grounded amounts only."""

from __future__ import annotations

import re
import time

from app.core.config import Settings
from app.core.security import detect_prompt_injection_signals
from app.pipeline.ingestion import IngestedDocument
from app.providers.base import ExtractionProvider, RawExtractionResult
from app.providers.deterministic import MODEL_IDENTIFIER, DeterministicOCRProvider
from app.providers.ollama_provider import OllamaTextProvider
from app.schemas.invoice import ProviderStatusResponse


class HybridProvider(ExtractionProvider):
    name = "hybrid"
    display_name = "Rules + local fallback for missing amounts"
    mode = "text_llm"
    cloud_service = False

    def __init__(self, settings: Settings):
        self.rules = DeterministicOCRProvider()
        self.local = OllamaTextProvider(settings)
        self.identifier = f"{MODEL_IDENTIFIER}+{settings.ollama_model}"

    def get_status(self) -> ProviderStatusResponse:
        return self.with_status(self.local.get_status())

    def with_status(self, local: ProviderStatusResponse) -> ProviderStatusResponse:
        return local.model_copy(
            update={
                "name": self.name,
                "display_name": self.display_name,
                "model_identifier": self.identifier,
            }
        )

    def extract(self, ingested: IngestedDocument, timeout_s: float = 60.0) -> RawExtractionResult:
        start = time.perf_counter()
        result = self.rules.extract(ingested)
        result.provider_name = self.name
        result.model_identifier = self.identifier
        missing = [k for k in ("subtotal", "tax", "total") if getattr(result.extracted, k) is None]
        result.raw_output = {"rules": result.raw_output, "missing": missing, "filled": [], "fallback": False}
        if not missing or detect_prompt_injection_signals(ingested.full_text):
            return result

        proposal = self.local.extract(ingested, timeout_s=timeout_s)
        # Accept only exact two-decimal monetary tokens in the same document.
        # The existing PO and arithmetic checks still decide the recommendation.
        amounts = set(
            re.findall(r"(?<![\d.,-])(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}(?![\d.,])", ingested.full_text)
        )
        printed = {v.replace(",", "") for v in amounts}
        filled = {
            k: getattr(proposal.extracted, k) for k in missing if getattr(proposal.extracted, k) in printed
        }
        result.extracted = result.extracted.model_copy(update=filled)
        result.raw_output.update({"fallback": True, "local": proposal.raw_output, "filled": sorted(filled)})
        result.latency_ms = round((time.perf_counter() - start) * 1000)
        result.prompt_tokens = proposal.prompt_tokens
        result.completion_tokens = proposal.completion_tokens
        return result
