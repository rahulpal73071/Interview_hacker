"""Unified streaming LLM router for Gemini, OpenAI, and OpenAI-compatible providers."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from google import genai
from google.genai import types as genai_types
from openai import AsyncOpenAI

from app.config import Settings
from app.models.schemas import AIProvider, ResponseLength

MAX_TOKENS_BY_LENGTH = {
    ResponseLength.CONCISE: 220,
    ResponseLength.BALANCED: 380,
    ResponseLength.DETAILED: 680,
}


@dataclass
class StreamChunk:
    text: str
    ttft_ms: float | None = None


class LLMRouter:
    """Routes streaming generation across Gemini, OpenAI, and OpenAI-compatible endpoints."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._openai_clients: dict[tuple[str, str], AsyncOpenAI] = {}
        self._gemini_clients: dict[str, genai.Client] = {}

    def resolve_model(self, provider: AIProvider, requested_model: str | None) -> str:
        if requested_model and requested_model.strip():
            return requested_model.strip()
        if provider == AIProvider.GEMINI:
            return self.settings.gemini_model
        if provider == AIProvider.OPENAI:
            return self.settings.openai_model
        return self.settings.openai_compat_model

    def is_provider_configured(self, provider: AIProvider) -> tuple[bool, str]:
        if provider == AIProvider.GEMINI:
            if not self.settings.gemini_api_key:
                return False, "Gemini API key is not configured. Add it in Settings."
            return True, ""
        if provider == AIProvider.OPENAI:
            if not self.settings.openai_api_key:
                return False, "OpenAI API key is not configured. Add it in Settings."
            return True, ""
        if not self.settings.openai_compat_base_url:
            return False, "OpenAI-compatible base URL is not configured."
        return True, ""

    def _get_openai_client(self, api_key: str, base_url: str | None) -> AsyncOpenAI:
        cache_key = (api_key, base_url or "")
        if cache_key not in self._openai_clients:
            self._openai_clients[cache_key] = AsyncOpenAI(
                api_key=api_key or "not-needed",
                base_url=base_url or None,
                timeout=30.0,
                max_retries=1,
            )
        return self._openai_clients[cache_key]

    def _get_gemini_client(self, api_key: str) -> genai.Client:
        if api_key not in self._gemini_clients:
            self._gemini_clients[api_key] = genai.Client(api_key=api_key)
        return self._gemini_clients[api_key]

    async def stream_answer(
        self,
        provider: AIProvider,
        model: str,
        system_prompt: str,
        user_prompt: str,
        response_length: ResponseLength,
        cancel_event: asyncio.Event | None = None,
    ) -> AsyncIterator[StreamChunk]:
        max_tokens = MAX_TOKENS_BY_LENGTH[response_length]
        t_start = time.perf_counter()
        first_token_sent = False

        if provider == AIProvider.GEMINI:
            client = self._get_gemini_client(self.settings.gemini_api_key)
            config = genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.35,
                max_output_tokens=max_tokens,
            )
            stream = await client.aio.models.generate_content_stream(
                model=model,
                contents=user_prompt,
                config=config,
            )
            async for chunk in stream:
                if cancel_event and cancel_event.is_set():
                    break
                text = getattr(chunk, "text", None) or ""
                if not text:
                    continue
                ttft = None
                if not first_token_sent:
                    first_token_sent = True
                    ttft = round((time.perf_counter() - t_start) * 1000, 2)
                yield StreamChunk(text=text, ttft_ms=ttft)
            return

        # OpenAI or OpenAI-compatible
        if provider == AIProvider.OPENAI:
            client = self._get_openai_client(self.settings.openai_api_key, None)
        else:
            client = self._get_openai_client(
                self.settings.openai_compat_api_key or "ollama",
                self.settings.openai_compat_base_url,
            )

        stream = await client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.35,
            max_tokens=max_tokens,
            stream=True,
        )
        try:
            async for event in stream:
                if cancel_event and cancel_event.is_set():
                    break
                if not event.choices:
                    continue
                delta = event.choices[0].delta
                text = getattr(delta, "content", None) or ""
                if not text:
                    continue
                ttft = None
                if not first_token_sent:
                    first_token_sent = True
                    ttft = round((time.perf_counter() - t_start) * 1000, 2)
                yield StreamChunk(text=text, ttft_ms=ttft)
        finally:
            await stream.close()
