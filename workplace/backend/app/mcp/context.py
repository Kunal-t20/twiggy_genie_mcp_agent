from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from mcp.types import Tool, ToolAnnotations
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings


@dataclass(frozen=True)
class ToolContext:
    session: AsyncSession
    user_id: UUID
    settings: Settings


@dataclass(frozen=True)
class ToolSpec[Input: BaseModel, Output: BaseModel]:
    name: str
    description: str
    input_type: type[Input]
    output_type: type[Output]
    handler: Callable[[ToolContext, Input], Awaitable[Output]]
    read_only: bool = False

    def definition(self) -> Tool:
        return Tool(
            name=self.name,
            description=self.description,
            inputSchema=self.input_type.model_json_schema(),
            outputSchema=self.output_type.model_json_schema(),
            annotations=ToolAnnotations(
                readOnlyHint=self.read_only,
                openWorldHint=False,
            ),
        )
