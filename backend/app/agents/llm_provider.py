"""Pluggable LLM provider gateway supporting OpenAI and safe deterministic dev mode."""

from abc import ABC, abstractmethod
import json
from typing import Any, Optional

from app.core.config import get_settings
from app.core.logging import logger


class BaseLLMProvider(ABC):
    """Extension point for OpenAI, Anthropic, Azure, or local Ollama/vLLM providers."""

    @abstractmethod
    async def generate_json(self, system_prompt: str, user_prompt: str) -> Optional[dict[str, Any]]:
        """Return structured JSON output from the model, or None if unavailable."""


class OpenAILLMProvider(BaseLLMProvider):
    """Live OpenAI API integration via langchain-openai / official OpenAI client."""

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def generate_json(self, system_prompt: str, user_prompt: str) -> Optional[dict[str, Any]]:
        try:
            from openai import AsyncOpenAI

            client = AsyncOpenAI(api_key=self.api_key)
            resp = await client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                temperature=0.2,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            content = resp.choices[0].message.content or "{}"
            return json.loads(content)
        except Exception as exc:
            logger.warning("OpenAI call failed, falling back safely: %s", exc)
            return None


class SafeDevLLMProvider(BaseLLMProvider):
    """Deterministic non-hallucinating fallback when OPENAI_API_KEY is not configured."""

    async def generate_json(self, system_prompt: str, user_prompt: str) -> Optional[dict[str, Any]]:
        return None


def get_llm_provider() -> tuple[BaseLLMProvider, str]:
    settings = get_settings()
    mode = settings.effective_ai_mode
    if mode == "openai":
        return OpenAILLMProvider(settings.OPENAI_API_KEY, settings.OPENAI_MODEL), "openai"
    return SafeDevLLMProvider(), "safe_dev"
