from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.schemas.cart import BudgetQuery, ChangeQuantity
from app.schemas.dataset import DishId, RestaurantId
from app.schemas.order import CancelOrderRequest, OrderView, PlaceOrderRequest
from app.schemas.restaurant import MenuFilters


class MenuInput(MenuFilters):
    restaurant_id: RestaurantId


class UpdateCartInput(ChangeQuantity):
    dish_id: DishId


class RemoveCartInput(BudgetQuery):
    dish_id: DishId


class PlaceOrderInput(PlaceOrderRequest):
    confirmation_id: Annotated[str, StringConstraints(min_length=1, max_length=160)]
    approval_id: (
        Annotated[str, StringConstraints(min_length=1, max_length=160)] | None
    ) = None


class TrackOrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID


class CancelOrderInput(CancelOrderRequest):
    order_id: UUID


class TrackedOrder(OrderView):
    cancellation_eligible: bool
