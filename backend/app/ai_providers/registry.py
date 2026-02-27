from app.ai_providers.base import AIProviderBase
from app.ai_providers.cerebras import CerebrasProvider
from app.ai_providers.groq import GroqProvider
from app.ai_providers.huggingface import HuggingFaceProvider
from app.ai_providers.openrouter import OpenRouterProvider
from app.models import AIProvider

_providers: dict[AIProvider, AIProviderBase] = {
    AIProvider.OPENROUTER: OpenRouterProvider(),
    AIProvider.GROQ: GroqProvider(),
    AIProvider.HUGGINGFACE: HuggingFaceProvider(),
    AIProvider.CEREBRAS: CerebrasProvider(),
}


def get_provider(provider_type: AIProvider) -> AIProviderBase:
    provider = _providers.get(provider_type)
    if not provider:
        raise ValueError(f"Unknown AI provider: {provider_type}")
    return provider
