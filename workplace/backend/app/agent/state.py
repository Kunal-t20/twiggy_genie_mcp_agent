from datetime import datetime
from typing import Any, Literal, TypedDict
from uuid import UUID, uuid4

from langchain_core.messages import BaseMessage
from pydantic import BaseModel, Field

from app.schemas.cart import CartView
from app.schemas.dish import MenuDish
from app.schemas.order import OrderPreview
from app.schemas.restaurant import SelectionLimits


class Memory(BaseModel):
    limits: SelectionLimits = Field(default_factory=SelectionLimits)
    allergy_unresolved: bool = False
    choices: list[MenuDish] = Field(default_factory=list)
    restaurant_names: dict[str, str] = Field(default_factory=dict)
    cart: CartView | None = None
    last_dish_id: str | None = None
    last_order_id: UUID | None = None
    pending_clarification: str | None = None
    cuisine: str | None = None
    cuisine_unsupported: bool = False
    restaurant_name: str | None = None
    city: str | None = None


class PendingCheckout(BaseModel):
    approval_id: UUID = Field(default_factory=uuid4)
    stage: Literal["initial", "additional"] = "initial"
    preview: OrderPreview

    @property
    def expires_at(self) -> datetime:
        return self.preview.expires_at

    def display(self) -> dict[str, Any]:
        return {
            **self.preview.model_dump(mode="json", exclude={"confirmation_id"}),
            "approval_id": str(self.approval_id),
            "stage": self.stage,
        }


class AgentState(TypedDict, total=False):
    conversation_id: str
    messages: list[BaseMessage]
    intent: str
    constraints: dict[str, Any]
    pending_clarification: str | None
    selected_dishes: list[str]
    calls: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]
    model_text: list[str]
    stop: bool
    error: str
    final_response: str
    recommendations: list[dict[str, Any]]
