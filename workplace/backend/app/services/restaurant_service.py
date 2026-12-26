from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.core.config import Settings
from app.guardrails.validator import validate_dish
from app.repositories.restaurant_repository import (
    find_menu,
    find_restaurants,
    get_restaurant,
)
from app.schemas.dish import DishSummary, MenuDish, RestaurantMatch, RestaurantMenu
from app.schemas.restaurant import (
    DeliveryETA,
    MenuFilters,
    Page,
    RestaurantFilters,
    RestaurantSummary,
)
from app.services.eta_service import delivery_details, dish_eta_sql, estimate_eta
from app.services.ordering_safety import ordering_restrictions, require_resolved
from app.services.user_service import require_commerce_user


async def search_restaurants(
    session: AsyncSession, user_id: UUID, filters: RestaurantFilters, settings: Settings
) -> Page[RestaurantMatch]:
    user = await require_commerce_user(session, user_id)
    restrictions, unresolved = await ordering_restrictions(
        session, user, filters.constraints
    )
    require_resolved(unresolved)
    delivery = delivery_details(user)
    rows = await find_restaurants(
        session,
        filters,
        filters.city or user.city,
        restrictions,
        dish_eta_sql(delivery, settings),
    )
    items = []
    for restaurant, dish, minutes in rows[: filters.limit]:
        validate_dish(restrictions, dish, filters.constraints)
        items.append(
            RestaurantMatch(
                restaurant=RestaurantSummary.model_validate(restaurant),
                matching_dish=MenuDish(
                    **DishSummary.model_validate(dish).model_dump(),
                    eta=DeliveryETA(
                        minutes=int(minutes), uses_city_center=delivery.uses_city_center
                    ),
                ),
            )
        )
    return Page[RestaurantMatch](
        items=items,
        limit=filters.limit,
        offset=filters.offset,
        has_more=len(rows) > filters.limit,
    )


async def get_menu(
    session: AsyncSession,
    user_id: UUID,
    restaurant_id: str,
    filters: MenuFilters,
    settings: Settings,
) -> RestaurantMenu:
    user = await require_commerce_user(session, user_id)
    restaurant = await get_restaurant(session, restaurant_id)
    if restaurant is None:
        raise CommerceError(
            "RESTAURANT_NOT_FOUND", "Choose a restaurant from the catalog."
        )
    restrictions, unresolved = await ordering_restrictions(
        session, user, filters.constraints
    )
    require_resolved(unresolved)
    delivery = delivery_details(user)
    dishes = await find_menu(
        session, restaurant_id, restrictions, filters, dish_eta_sql(delivery, settings)
    )
    items = []
    for dish in dishes[: filters.limit]:
        validate_dish(restrictions, dish, filters.constraints)
        items.append(
            MenuDish(
                **DishSummary.model_validate(dish).model_dump(),
                eta=estimate_eta(restaurant, delivery, dish.prep_minutes, settings),
            )
        )
    return RestaurantMenu(
        restaurant=RestaurantSummary.model_validate(restaurant),
        items=items,
        limit=filters.limit,
        offset=filters.offset,
        has_more=len(dishes) > filters.limit,
    )
