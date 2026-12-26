from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.core.config import Settings
from app.guardrails.budget import check_budget
from app.guardrails.validator import (
    DishRestrictions,
    validate_dish,
    validate_restaurant_open,
    validate_selection_totals,
)
from app.models import Cart, CartItem, User
from app.models.cart import MAX_QUANTITY
from app.repositories.cart_repository import (
    CartLine,
    cart_lines,
    clear_cart_items,
    find_cart,
)
from app.repositories.restaurant_repository import get_dish_for_cart
from app.schemas.cart import CartIssue, CartView, LineItem
from app.schemas.restaurant import RestaurantSummary, SelectionLimits
from app.services.eta_service import delivery_details, estimate_eta
from app.services.ordering_safety import ordering_restrictions, require_resolved
from app.services.user_service import require_commerce_user


def line_items(lines: list[CartLine]) -> list[LineItem]:
    return [
        LineItem(
            dish_id=dish.id,
            name=dish.name,
            quantity=item.quantity,
            unit_price=dish.price,
            line_total=item.quantity * dish.price,
        )
        for item, dish, _ in lines
    ]


async def _view(
    session: AsyncSession,
    user: User,
    cart: Cart | None,
    lines: list[CartLine],
    budget: int | None,
    restrictions: DishRestrictions | None = None,
) -> CartView:
    shared, unresolved = await ordering_restrictions(session, user)
    effective = restrictions or shared
    items = line_items(lines)
    total = sum(item.line_total for item in items)
    issues = []
    for _, dish, restaurant in lines:
        try:
            validate_restaurant_open(restaurant)
            require_resolved(unresolved)
            validate_dish(effective, dish)
        except CommerceError as error:
            issues.append(
                CartIssue(code=error.code, message=error.message, dish_id=dish.id)
            )
    return CartView(
        version=cart.version if cart else 0,
        restaurant=RestaurantSummary.model_validate(lines[0][2]) if lines else None,
        items=items,
        subtotal=total,
        total=total,
        budget=check_budget(user.default_budget, budget, total),
        issues=issues,
    )


async def get_cart(
    session: AsyncSession, user_id: UUID, budget: int | None = None
) -> CartView:
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        return await _view(
            session,
            user,
            await find_cart(session, user_id),
            await cart_lines(session, user_id),
            budget,
        )


def _check_quantity(quantity: int) -> None:
    if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
        raise CommerceError(
            "INVALID_QUANTITY", f"Use a whole-number quantity from 1 to {MAX_QUANTITY}."
        )


async def _change_item(
    session: AsyncSession,
    user_id: UUID,
    dish_id: str,
    quantity: int,
    budget: int | None,
    *,
    adding: bool,
    limits: SelectionLimits | None = None,
    settings: Settings | None = None,
) -> CartView:
    _check_quantity(quantity)
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        restrictions, unresolved = await ordering_restrictions(session, user, limits)
        require_resolved(unresolved)
        cart = await find_cart(session, user_id)
        lines = await cart_lines(session, user_id, lock_catalog=True)
        match = next((line for line in lines if line[0].dish_id == dish_id), None)
        if match is None:
            dish_result = await get_dish_for_cart(session, dish_id) if adding else None
            if dish_result is None:
                raise CommerceError(
                    "DISH_NOT_FOUND",
                    "Choose a catalog dish to add or an existing cart item to update.",
                )
            dish, restaurant = dish_result
            if lines and lines[0][2].id != restaurant.id:
                raise CommerceError(
                    "RESTAURANT_CONFLICT",
                    "Clear the current cart before choosing another restaurant.",
                    restaurant_id=lines[0][2].id,
                )
            validate_restaurant_open(restaurant)
            validate_dish(restrictions, dish, limits)
            if cart is None:
                cart = Cart(user_id=user_id, version=0)
                session.add(cart)
                await session.flush()
            session.add(CartItem(user_id=user_id, dish_id=dish_id, quantity=quantity))
            cart.version += 1
        else:
            item, _, _ = match
            updated = item.quantity + quantity if adding else quantity
            _check_quantity(updated)
            if updated != item.quantity:
                item.quantity = updated
                cart.version += 1
        for _, dish, restaurant in lines:
            validate_restaurant_open(restaurant)
            validate_dish(restrictions, dish, limits)
        current_lines = await cart_lines(session, user_id)
        view = await _view(session, user, cart, current_lines, budget, restrictions)
        if limits is not None:
            eta = None
            if (
                limits.max_eta_minutes is not None
                and settings is not None
                and current_lines
            ):
                eta = estimate_eta(
                    current_lines[0][2],
                    delivery_details(user),
                    max(dish.prep_minutes for _, dish, _ in current_lines),
                    settings,
                ).minutes
            validate_selection_totals(limits, view.total, eta)
        return view


async def add_item(
    session: AsyncSession,
    user_id: UUID,
    dish_id: str,
    quantity: int,
    budget: int | None = None,
    *,
    limits: SelectionLimits | None = None,
    settings: Settings | None = None,
) -> CartView:
    return await _change_item(
        session,
        user_id,
        dish_id,
        quantity,
        budget,
        adding=True,
        limits=limits,
        settings=settings,
    )


async def update_item(
    session: AsyncSession,
    user_id: UUID,
    dish_id: str,
    quantity: int,
    budget: int | None = None,
    *,
    limits: SelectionLimits | None = None,
    settings: Settings | None = None,
) -> CartView:
    return await _change_item(
        session,
        user_id,
        dish_id,
        quantity,
        budget,
        adding=False,
        limits=limits,
        settings=settings,
    )


async def remove_item(
    session: AsyncSession, user_id: UUID, dish_id: str, budget: int | None = None
) -> CartView:
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        cart = await find_cart(session, user_id)
        lines = await cart_lines(session, user_id)
        for line in lines:
            if line[0].dish_id == dish_id:
                await session.delete(line[0])
                cart.version += 1
                return await _view(
                    session,
                    user,
                    cart,
                    [remaining for remaining in lines if remaining is not line],
                    budget,
                )
        raise CommerceError("DISH_NOT_FOUND", "This dish is not in your cart.")


async def clear_cart(
    session: AsyncSession, user_id: UUID, budget: int | None = None
) -> CartView:
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        cart = await find_cart(session, user_id)
        if cart and await cart_lines(session, user_id):
            await clear_cart_items(session, cart)
        return await _view(session, user, cart, [], budget)
