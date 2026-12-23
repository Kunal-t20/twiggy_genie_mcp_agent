from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models.order import OrderStatus
from app.schemas.cart import BudgetInfo, LineItem
from app.schemas.restaurant import DeliveryETA, Page, RestaurantSummary


class DeliveryDetails(BaseModel):
    address: str
    city: str
    latitude: float
    longitude: float
    uses_city_center: bool


class CheckoutSummary(BaseModel):
    restaurant: RestaurantSummary
    items: list[LineItem]
    subtotal: int
    total: int
    eta: DeliveryETA
    delivery: DeliveryDetails
    budget: BudgetInfo
    additional_confirmation_required: bool
    warnings: list[str]


class OrderPreview(CheckoutSummary):
    confirmation_id: str
    expires_at: datetime
    cart_version: int


class ConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_id: str | None = None


class PlaceOrderRequest(ConfirmationRequest):
    approval_id: str | None = None


class AdditionalApproval(BaseModel):
    confirmation_id: str
    approval_id: str
    expires_at: datetime


class CancelOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
        ]
        | None
    ) = None


class StatusEvent(BaseModel):
    status: OrderStatus
    at: datetime


class OrderView(BaseModel):
    id: UUID
    restaurant_id: str
    restaurant_name: str
    items: list[LineItem]
    subtotal: int
    total: int
    eta: DeliveryETA
    delivery: DeliveryDetails
    status: OrderStatus
    status_history: list[StatusEvent]
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None
    cancellation_reason: str | None


OrderPage = Page[OrderView]
