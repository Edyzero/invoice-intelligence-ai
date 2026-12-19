"""Provider registry ensuring explicit selection and zero silent cloud fallback."""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.providers.base import ExtractionProvider, ProviderUnavailableError
from app.providers.deterministic import DeterministicOCRProvider
from app.providers.fixture_provider import FixtureProvider
from app.providers.gemini_provider import GeminiMultimodalProvider
from app.providers.hybrid import HybridProvider
from app.providers.ollama_provider import OllamaTextProvider
from app.schemas.invoice import ProviderStatusResponse


def get_all_providers(settings: Settings | None = None) -> dict[str, ExtractionProvider]:
    cfg = settings or get_settings()
    return {
        "deterministic": DeterministicOCRProvider(),
        "ollama": OllamaTextProvider(cfg),
        "hybrid": HybridProvider(cfg),
        "gemini": GeminiMultimodalProvider(cfg),
        "fixture": FixtureProvider(cfg),
    }


def list_provider_statuses(settings: Settings | None = None) -> list[ProviderStatusResponse]:
    providers = get_all_providers(settings)
    # Both text providers depend on the same Ollama instance and model.
    local = providers["ollama"].get_status()
    return [
        p.with_status(local) if isinstance(p, HybridProvider)
        else local if name == "ollama" else p.get_status()
        for name, p in providers.items()
    ]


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
