"""Provider registry ensuring explicit selection and zero silent cloud fallback."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.providers.base import ExtractionProvider, ProviderUnavailableError
from app.providers.deterministic import DeterministicOCRProvider
from app.providers.fixture_provider import FixtureProvider
from app.providers.gemini_provider import GeminiMultimodalProvider
from app.providers.ollama_provider import OllamaTextProvider
from app.schemas.invoice import ProviderStatusResponse


def get_all_providers(settings: Settings | None = None) -> dict[str, ExtractionProvider]:
    cfg = settings or get_settings()
    return {
        "deterministic": DeterministicOCRProvider(),
        "ollama": OllamaTextProvider(cfg),
        "gemini": GeminiMultimodalProvider(cfg),
        "fixture": FixtureProvider(cfg),
    }


def list_provider_statuses(settings: Settings | None = None) -> list[ProviderStatusResponse]:
    providers = get_all_providers(settings)
    return [p.get_status() for p in providers.values()]


def resolve_provider(name: str, settings: Settings | None = None) -> ExtractionProvider:
    providers = get_all_providers(settings)
    key = (name or "deterministic").strip().lower()
    if key not in providers:
        raise ProviderUnavailableError(f"Unknown extraction provider '{name}'. Valid options: {', '.join(providers)}")
    provider = providers[key]
    status = provider.get_status()
    if not status.available:
        raise ProviderUnavailableError(status.reason)
    return provider
