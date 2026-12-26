from sqlalchemy import Row, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.guardrails.allergens import ALLERGEN_VALUES
from app.guardrails.diet import allowed_dish_types
from app.guardrails.validator import DishRestrictions
from app.models import Dish, Restaurant
from app.schemas.restaurant import MenuFilters, RestaurantFilters, SelectionLimits


async def catalog_cuisines(session: AsyncSession) -> tuple[str, ...]:
    statement = select(Restaurant.cuisine).distinct().order_by(Restaurant.cuisine)
    return tuple(await session.scalars(statement))


def eligible_dishes(
    restrictions: DishRestrictions,
    max_price: int | None,
    name: str | None,
    limits: SelectionLimits | None = None,
):
    predicates = [
        Dish.veg_type.in_(allowed_dish_types(restrictions.diet)),
        Dish.allergens.contained_by(list(ALLERGEN_VALUES)),
    ]
    if restrictions.diet == "jain":
        predicates.append(Dish.jain_friendly.is_(True))
    if restrictions.allergens:
        predicates.append(~Dish.allergens.overlap(list(restrictions.allergens)))
    if max_price is not None:
        predicates.append(Dish.price <= max_price)
    if name is not None:
        predicates.append(Dish.name.icontains(name, autoescape=True))
    if limits:
        if limits.exclude_dish_ids:
            predicates.append(Dish.id.not_in(limits.exclude_dish_ids))
        if limits.max_price is not None:
            predicates.append(Dish.price <= limits.max_price)
        if limits.min_spice_level is not None:
            predicates.append(Dish.spice_level >= limits.min_spice_level)
    return predicates


async def find_restaurants(
    session: AsyncSession,
    filters: RestaurantFilters,
    city: str,
    restrictions: DishRestrictions,
    eta_expression,
) -> list[Row[tuple[Restaurant, Dish, float]]]:
    match = (
        select(Dish.id.label("dish_id"), eta_expression.label("eta_minutes"))
        .where(
            Dish.restaurant_id == Restaurant.id,
            *eligible_dishes(
                restrictions, filters.max_price, filters.dish, filters.constraints
            ),
        )
        .order_by(Dish.prep_minutes, Dish.price, Dish.id)
        .limit(1)
        .correlate(Restaurant)
        .lateral()
    )
    statement = (
        select(Restaurant, Dish, match.c.eta_minutes)
        .select_from(Restaurant)
        .join(match, true())
        .join(Dish, Dish.id == match.c.dish_id)
        .where(Restaurant.city == city)
        .order_by(Restaurant.rating.desc(), Restaurant.id)
        .offset(filters.offset)
        .limit(filters.limit + 1)
    )
    if filters.name is not None:
        statement = statement.where(
            Restaurant.name.icontains(filters.name, autoescape=True)
        )
    if filters.cuisine is not None:
        statement = statement.where(
            func.lower(Restaurant.cuisine) == filters.cuisine.lower()
        )
    if filters.min_rating is not None:
        statement = statement.where(Restaurant.rating >= filters.min_rating)
    if filters.max_eta_minutes is not None:
        statement = statement.where(match.c.eta_minutes <= filters.max_eta_minutes)
    if filters.constraints and filters.constraints.max_eta_minutes is not None:
        statement = statement.where(
            match.c.eta_minutes <= filters.constraints.max_eta_minutes
        )
    if filters.open_only:
        statement = statement.where(Restaurant.is_open.is_(True))
    return list((await session.execute(statement)).all())


async def get_restaurant(
    session: AsyncSession, restaurant_id: str
) -> Restaurant | None:
    return await session.get(Restaurant, restaurant_id)


async def find_menu(
    session: AsyncSession,
    restaurant_id: str,
    restrictions: DishRestrictions,
    filters: MenuFilters,
    eta_expression=None,
) -> list[Dish]:
    statement = (
        select(Dish)
        .where(
            Dish.restaurant_id == restaurant_id,
            *eligible_dishes(
                restrictions, filters.max_price, filters.dish, filters.constraints
            ),
        )
        .order_by(Dish.name, Dish.id)
        .offset(filters.offset)
        .limit(filters.limit + 1)
    )
    if filters.constraints and filters.constraints.max_eta_minutes is not None:
        statement = statement.join(Restaurant).where(
            eta_expression <= filters.constraints.max_eta_minutes
        )
    return list((await session.scalars(statement)).all())


async def get_dish_for_cart(
    session: AsyncSession, dish_id: str
) -> Row[tuple[Dish, Restaurant]] | None:
    statement = (
        select(Dish, Restaurant)
        .join(Restaurant)
        .where(Dish.id == dish_id)
        .with_for_update(read=True, of=(Dish, Restaurant))
    )
    return (await session.execute(statement)).one_or_none()
