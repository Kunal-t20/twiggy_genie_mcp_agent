from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.dataset import DishId
from app.schemas.user import Allergens, Budget, City, Diet

FilterText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
MaxPrice = Annotated[int, Field(ge=0, le=2_147_483_647)]


class PageQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=10_000)


class SelectionLimits(BaseModel):
    """Additional constraints may narrow the authenticated account's choices."""

    model_config = ConfigDict(extra="forbid")

    diet: Diet | None = None
    exclude_allergens: Allergens = Field(default_factory=list)
    max_total: Budget | None = None
    max_price: MaxPrice | None = None
    max_eta_minutes: int | None = Field(default=None, ge=1, le=100_000)
    min_spice_level: int | None = Field(default=None, ge=0, le=5)
    exclude_dish_ids: list[DishId] = Field(default_factory=list, max_length=5)


class RestaurantFilters(PageQuery):
    constraints: SelectionLimits | None = None
    city: City | None = None
    name: FilterText | None = None
    cuisine: FilterText | None = None
    dish: FilterText | None = None
    max_price: MaxPrice | None = None
    min_rating: float | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, ge=1, le=100_000)
    open_only: bool = True


class MenuFilters(PageQuery):
    constraints: SelectionLimits | None = None
    dish: FilterText | None = None
    max_price: MaxPrice | None = None


class DeliveryETA(BaseModel):
    minutes: int
    uses_city_center: bool
    estimated: Literal[True] = True


class RestaurantSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    open_hours: str
    price_band: int


class Page[Item](BaseModel):
    items: list[Item]
    limit: int
    offset: int
    has_more: bool
