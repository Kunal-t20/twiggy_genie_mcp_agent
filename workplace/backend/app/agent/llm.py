import asyncio
from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import AIMessageChunk, HumanMessage
from mcp.types import Tool

from app.core.config import Settings


class ProviderUnavailable(Exception):
    pass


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
            raise ProviderUnavailable(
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
                    raise ProviderUnavailable(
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
