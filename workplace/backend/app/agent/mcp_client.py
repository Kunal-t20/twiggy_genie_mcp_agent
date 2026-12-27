from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import Tool
from pydantic import ValidationError

from app.core.config import Settings
from app.schemas.order import AdditionalApproval


class ToolFailure(Exception):
    def __init__(self, code: str, message: str, *, uncertain: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.uncertain = uncertain


class GenieMCP:
    def __init__(
        self,
        settings: Settings,
        http: httpx.AsyncClient,
        session: ClientSession,
        tools: list[Tool],
    ):
        self.settings = settings
        self.http = http
        self.session = session
        self.tools = {tool.name: tool for tool in tools}

    async def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        try:
            result = await self.session.call_tool(
                name,
                arguments,
                read_timeout_seconds=timedelta(
                    seconds=self.settings.genie_tool_timeout
                ),
            )
        except Exception:  # noqa: BLE001 - Transport failures must not expose request headers or bodies.
            raise ToolFailure(
                "MCP_UNAVAILABLE",
                "The commerce response could not be verified.",
                uncertain=True,
            ) from None
        data = result.structuredContent
        if result.isError:
            code = (
                data.get("code", "MCP_ERROR") if isinstance(data, dict) else "MCP_ERROR"
            )
            if (
                not isinstance(code, str)
                or not code.isascii()
                or not code.replace("_", "").isalnum()
                or len(code) > 50
            ):
                code = "MCP_ERROR"
            raise ToolFailure(
                code,
                "I couldn't complete that request. Check the search or cart details, then try again.",
                uncertain=code in {"MCP_ERROR", "INTERNAL_ERROR"},
            )
        if not isinstance(data, dict):
            raise ToolFailure(
                "MCP_RESPONSE_INVALID",
                "The commerce response could not be verified.",
                uncertain=True,
            )
        return data

    async def additional_approval(self, confirmation_id: str) -> str:
        url = (
            str(self.settings.genie_mcp_url).removesuffix("/mcp")
            + "/api/orders/confirm"
        )
        try:
            response = await self.http.post(
                url, json={"confirmation_id": confirmation_id}
            )
            if response.is_error:
                detail = response.json().get("detail", {})
                code = (
                    detail.get("code", "APPROVAL_FAILED")
                    if isinstance(detail, dict)
                    else "APPROVAL_FAILED"
                )
                raise ToolFailure(code, "The additional approval could not be issued.")
            approval = AdditionalApproval.model_validate(response.json())
            if approval.confirmation_id != confirmation_id:
                raise ToolFailure(
                    "APPROVAL_FAILED",
                    "The additional approval did not match this preview.",
                )
            return approval.approval_id
        except (httpx.HTTPError, ValueError, ValidationError):
            raise ToolFailure(
                "APPROVAL_FAILED", "The additional approval could not be verified."
            ) from None


@asynccontextmanager
async def connect_mcp(settings: Settings, token: str):
    async with (
        httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            follow_redirects=False,
            timeout=settings.genie_tool_timeout + 1,
            trust_env=False,
        ) as http,
        streamable_http_client(
            str(settings.genie_mcp_url), http_client=http
        ) as transport,
        ClientSession(
            transport[0],
            transport[1],
            read_timeout_seconds=timedelta(seconds=settings.genie_tool_timeout),
        ) as session,
    ):
        await session.initialize()
        page = await session.list_tools()
        if page.nextCursor is not None:
            raise ToolFailure(
                "MCP_DISCOVERY_FAILED",
                "The configured commerce server returned unexpected tool pagination.",
            )
        yield GenieMCP(settings, http, session, page.tools)
