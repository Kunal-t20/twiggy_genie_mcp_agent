from pydantic import BaseModel, ConfigDict

from app.schemas.dataset import DishId, RestaurantId
from app.schemas.restaurant import DeliveryETA, Page, RestaurantSummary


class DishSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: DishId
    restaurant_id: RestaurantId
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class MenuDish(DishSummary):
    eta: DeliveryETA


class RestaurantMatch(BaseModel):
    restaurant: RestaurantSummary
    matching_dish: MenuDish


class RestaurantMenu(Page[MenuDish]):
    restaurant: RestaurantSummary
