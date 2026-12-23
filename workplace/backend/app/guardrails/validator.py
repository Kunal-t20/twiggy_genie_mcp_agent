from dataclasses import dataclass

from app.core.commerce_errors import CommerceError
from app.guardrails.allergens import check_allergens, safe_user_allergens
from app.guardrails.diet import allowed_dish_types, check_diet
from app.models import Dish, Restaurant, User
from app.schemas.restaurant import SelectionLimits


@dataclass(frozen=True)
class DishRestrictions:
    diet: str
    allergens: tuple[str, ...]


_DIET_ORDER = ("jain", "veg", "eggetarian", "nonveg")


def stricter_diet(first: str, second: str | None) -> str:
    allowed_dish_types(first)
    if second is None:
        return first
    allowed_dish_types(second)
    return min(first, second, key=_DIET_ORDER.index)


def user_restrictions(
    user: User, limits: SelectionLimits | None = None
) -> DishRestrictions:
    allergens = safe_user_allergens(user.allergens)
    return DishRestrictions(
        stricter_diet(user.dietary_preference, limits.diet if limits else None),
        tuple(
            dict.fromkeys((*allergens, *(limits.exclude_allergens if limits else [])))
        ),
    )


def validate_dish(
    restrictions: DishRestrictions, dish: Dish, limits: SelectionLimits | None = None
) -> None:
    check_diet(restrictions.diet, dish.veg_type, dish.jain_friendly)
    check_allergens(restrictions.allergens, dish.allergens)
    if limits:
        if limits.max_price is not None and dish.price > limits.max_price:
            raise CommerceError(
                "PRICE_LIMIT_EXCEEDED", "This item exceeds the requested dish price."
            )
        if (
            limits.min_spice_level is not None
            and dish.spice_level < limits.min_spice_level
        ):
            raise CommerceError(
                "SPICE_CONSTRAINT",
                "This item does not match the requested spice level.",
            )


def validate_selection_totals(
    limits: SelectionLimits | None, total: int, eta: int | None
) -> None:
    if limits is None:
        return
    if limits.max_total is not None and total > limits.max_total:
        raise CommerceError(
            "TOTAL_LIMIT_EXCEEDED", "The cart exceeds the explicit spending limit."
        )
    if limits.max_eta_minutes is not None and (
        eta is None or eta > limits.max_eta_minutes
    ):
        raise CommerceError(
            "ETA_LIMIT_EXCEEDED", "The cart exceeds the requested delivery time."
        )


def validate_restaurant_open(restaurant: Restaurant) -> None:
    if restaurant.is_open is not True:
        raise CommerceError(
            "RESTAURANT_CLOSED",
            "Choose an open restaurant before checking out.",
            restaurant_id=restaurant.id,
        )
