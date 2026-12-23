from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.models.cart import MAX_QUANTITY
from app.schemas.dataset import DishId
from app.schemas.restaurant import RestaurantSummary, SelectionLimits
from app.schemas.user import Budget

Quantity = Annotated[int, Field(strict=True, ge=1, le=MAX_QUANTITY)]


class BudgetQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget: Budget | None = None


class CartBudgetQuery(BudgetQuery):
    budget: int | None = Field(default=None, gt=0, le=2_147_483_647)


class CheckoutRequest(BudgetQuery):
    constraints: SelectionLimits | None = None


class ChangeQuantity(CheckoutRequest):
    quantity: Quantity


class AddCartItem(ChangeQuantity):
    dish_id: DishId


class BudgetInfo(BaseModel):
    default_budget: int
    requested_budget: int | None
    effective_budget: int
    exceeds_budget: bool
    over_by: int


class LineItem(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int


class CartIssue(BaseModel):
    code: str
    message: str
    dish_id: str


class CartView(BaseModel):
    version: int
    restaurant: RestaurantSummary | None
    items: list[LineItem]
    subtotal: int
    total: int
    budget: BudgetInfo
    issues: list[CartIssue]
