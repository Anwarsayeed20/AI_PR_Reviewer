import httpx
import structlog

from app.ai_providers.base import AIProviderBase
from app.models import ReviewerConfig
from app.settings import settings

logger = structlog.get_logger()

OPENROUTER_API = "https://openrouter.ai/api/v1/chat/completions"


class OpenRouterProvider(AIProviderBase):
    async def call_llm(
        self, system_prompt: str, user_prompt: str, config: ReviewerConfig
    ) -> str:
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                OPENROUTER_API,
                headers={
                    "Authorization": f"Bearer {settings.openrouter_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": config.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": config.temperature,
                    "max_tokens": config.max_tokens,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]
