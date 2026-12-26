import asyncio
from collections import deque
from collections.abc import AsyncIterator
from typing import Any

import httpx
from langchain_core.messages import AIMessageChunk, HumanMessage
from mcp.types import Tool

from app.core.config import Settings


class ProviderUnavailable(Exception):
    pass


class ProviderConfigurationError(ProviderUnavailable):
    pass


def provider_status(error: BaseException) -> int | None:
    pending = deque([error])
    seen = set()
    while pending:
        current = pending.popleft()
        if id(current) in seen:
            continue
        seen.add(id(current))
        for value in (
            getattr(current, "status_code", None),
            getattr(current, "code", None),
            getattr(getattr(current, "response", None), "status_code", None),
        ):
            if type(value) is int and 400 <= value <= 599:
                return value
        pending.extend(
            nested for nested in (current.__cause__, current.__context__) if nested
        )
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
    return None


def provider_failure(error: Exception) -> tuple[str, str]:
    status = provider_status(error)
    if isinstance(error, (TimeoutError, httpx.TimeoutException)) or status in {
        408,
        504,
    }:
        return "LLM_TIMEOUT", "Genie timed out. Try asking again in a moment."
    if status == 429:
        return (
            "PROVIDER_RATE_LIMIT",
            "Genie is receiving too many requests. Try again shortly.",
        )
    if status in {500, 502, 503}:
        return "PROVIDER_OVERLOADED", "Genie is temporarily busy. Try again shortly."
    if status in {401, 403}:
        return "PROVIDER_AUTH", "Genie's model access could not be verified."
    if isinstance(error, ProviderConfigurationError) or status == 404:
        return "PROVIDER_CONFIGURATION", "Genie's configured model is unavailable."
    if status in {400, 422}:
        return (
            "PROVIDER_REQUEST_REJECTED",
            "Genie's model could not process that request.",
        )
    return (
        "PROVIDER_UNAVAILABLE",
        "Genie is temporarily unavailable. Try again shortly.",
    )


class ChatProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._model = None
        self._probe = asyncio.Lock()
        self._verified = False

    def _load(self):
        config = self.settings
        if (
            not config.genie_model
            or not config.genie_api_key
            or not config.genie_api_key.get_secret_value().strip()
        ):
            raise ProviderConfigurationError(
                "Genie's model and provider key need to be configured."
            )
        if config.genie_provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=config.genie_model,
                api_key=config.genie_api_key,
                max_tokens=config.genie_max_output_tokens,
                temperature=0.1,
                request_timeout=config.genie_model_timeout,
                retries=1,
                include_thoughts=False,
            )
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=config.genie_model,
            api_key=config.genie_api_key,
            max_tokens=config.genie_max_output_tokens,
            temperature=0.1,
            timeout=config.genie_model_timeout,
            max_retries=0,
        )

    async def bind(self, tools: list[Tool]):
        async with self._probe:
            if self._model is None:
                self._model = self._load()
            if not self._verified:
                probe = {
                    "type": "function",
                    "function": {
                        "name": "verify_genie_tool_support",
                        "description": "Verify the model can propose a tool call.",
                        "parameters": {
                            "type": "object",
                            "properties": {"value": {"type": "string"}},
                            "required": ["value"],
                        },
                    },
                }
                async with asyncio.timeout(self.settings.genie_model_timeout):
                    reply = await self._model.bind_tools(
                        [probe], tool_choice="verify_genie_tool_support"
                    ).ainvoke(
                        [
                            HumanMessage(
                                content="Call verify_genie_tool_support with value ready."
                            )
                        ]
                    )
                if not any(
                    call["name"] == "verify_genie_tool_support"
                    for call in reply.tool_calls
                ):
                    raise ProviderConfigurationError(
                        "The configured model did not demonstrate tool calling."
                    )
                self._verified = True
        definitions = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema,
                },
            }
            for tool in tools
        ]
        return self._model.bind_tools(definitions)


async def collect_reply(model, messages: list[Any]) -> tuple[AIMessageChunk, list[str]]:
    combined: AIMessageChunk | None = None
    text: list[str] = []
    stream: AsyncIterator[AIMessageChunk] = model.astream(messages)
    async for chunk in stream:
        combined = chunk if combined is None else combined + chunk
        if chunk.text:
            text.append(chunk.text)
    if combined is None:
        raise ProviderUnavailable("The provider returned an empty response.")
    return combined, text
