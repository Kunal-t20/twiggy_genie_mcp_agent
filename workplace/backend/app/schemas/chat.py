from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    approval_id: UUID | None = None


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: UUID
    decision: Literal["approve", "decline"]


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime


class MessageView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: Literal["user", "assistant", "tool"]
    content: str
    details: dict[str, Any]
    created_at: datetime


class ConversationDetail(ConversationSummary):
    messages: list[MessageView]
    pending_checkout: dict[str, Any] | None


class TurnMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_calls: int = 0
    blocked_calls: int = 0
    tool_errors: int = 0
    provider_calls: int = 0
    provider_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    estimated_cost_usd: float | None = Field(default=None)
    approval_outcome: str | None = None
