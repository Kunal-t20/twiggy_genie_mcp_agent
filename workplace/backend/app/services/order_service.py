from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.core.config import Settings
from app.guardrails.budget import HIGH_VALUE_THRESHOLD, check_budget
from app.guardrails.validator import (
    DishRestrictions,
    validate_dish,
    validate_restaurant_open,
    validate_selection_totals,
)
from app.models import Cart, CheckoutConfirmation, Order, OrderItem, User
from app.models.order import OrderStatus
from app.repositories.cart_repository import cart_lines, clear_cart_items, find_cart
from app.repositories.order_repository import find_order, find_orders
from app.schemas.cart import LineItem
from app.schemas.order import (
    AdditionalApproval,
    CheckoutSummary,
    DeliveryDetails,
    OrderPage,
    OrderPreview,
    OrderView,
)
from app.schemas.restaurant import (
    DeliveryETA,
    PageQuery,
    RestaurantSummary,
    SelectionLimits,
)
from app.services.cart_service import line_items
from app.services.confirmation_service import (
    create_confirmation,
    has_additional_approval,
    issue_additional_approval,
    require_confirmation,
    require_unused_confirmation,
)
from app.services.eta_service import delivery_details, estimate_eta
from app.services.order_simulator import cancellation_eligible, status_history, utc_now
from app.services.ordering_safety import ordering_restrictions, require_resolved
from app.services.user_service import require_commerce_user


async def _checkout(
    session: AsyncSession,
    user: User,
    cart: Cart | None,
    budget: int | None,
    settings: Settings,
    limits: SelectionLimits | None = None,
) -> tuple[CheckoutSummary, DishRestrictions]:
    lines = await cart_lines(session, user.id, lock_catalog=True)
    if cart is None or not lines:
        raise CommerceError(
            "EMPTY_CART", "Add at least one dish before previewing your order."
        )

    restrictions, unresolved = await ordering_restrictions(session, user, limits)
    require_resolved(unresolved)
    restaurant = lines[0][2]
    validate_restaurant_open(restaurant)
    for _, dish, item_restaurant in lines:
        if item_restaurant.id != restaurant.id:
            raise CommerceError(
                "RESTAURANT_CONFLICT", "Keep dishes from one restaurant in your cart."
            )
        validate_dish(restrictions, dish, limits)
    items = line_items(lines)
    total = sum(item.line_total for item in items)
    checked_budget = check_budget(user.default_budget, budget, total)
    warnings = []
    if checked_budget.exceeds_budget:
        warnings.append("BUDGET_EXCEEDED")
    if total > HIGH_VALUE_THRESHOLD:
        warnings.append("HIGH_VALUE_ORDER")
    delivery = delivery_details(user)
    eta = estimate_eta(
        restaurant, delivery, max(dish.prep_minutes for _, dish, _ in lines), settings
    )
    validate_selection_totals(limits, total, eta.minutes)
    return CheckoutSummary(
        restaurant=RestaurantSummary.model_validate(restaurant),
        items=items,
        subtotal=total,
        total=total,
        budget=checked_budget,
        delivery=delivery,
        eta=eta,
        additional_confirmation_required=bool(warnings),
        warnings=warnings,
    ), restrictions


async def preview_order(
    session: AsyncSession,
    user_id: UUID,
    settings: Settings,
    budget: int | None = None,
    *,
    limits: SelectionLimits | None = None,
) -> OrderPreview:
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        cart = await find_cart(session, user_id)
        summary, safety = await _checkout(session, user, cart, budget, settings, limits)
        token, record = create_confirmation(
            session,
            user_id,
            cart.version,
            summary,
            utc_now(),
            settings.confirmation_expire_minutes,
        )
        record.snapshot = {
            **record.snapshot,
            "effective_safety": {**asdict(safety), "allergens": list(safety.allergens)},
        }
        if limits is not None:
            record.snapshot["selection_limits"] = limits.model_dump(mode="json")
        return OrderPreview(
            **summary.model_dump(),
            confirmation_id=token,
            expires_at=record.expires_at,
            cart_version=record.cart_version,
        )


async def _revalidate_checkout(
    session: AsyncSession, user: User, confirmation_id: str | None, settings: Settings
) -> tuple[CheckoutConfirmation, Cart, CheckoutSummary]:
    record = await require_confirmation(session, user.id, confirmation_id)
    require_unused_confirmation(record, utc_now())
    cart = await find_cart(session, user.id)
    if cart is None or cart.version != record.cart_version:
        raise CommerceError(
            "CART_CHANGED", "Preview your updated cart before placing an order."
        )
    previous = CheckoutSummary.model_validate(record.snapshot)
    extra = record.snapshot.get("selection_limits")
    limits = SelectionLimits.model_validate(extra) if extra is not None else None
    summary, safety = await _checkout(
        session, user, cart, previous.budget.requested_budget, settings, limits
    )
    prior_safety = record.snapshot.get("effective_safety")
    if summary != previous or (
        prior_safety is not None
        and prior_safety != {**asdict(safety), "allergens": list(safety.allergens)}
    ):
        raise CommerceError(
            "CART_CHANGED",
            "Checkout details changed. Review a new preview before ordering.",
        )
    return record, cart, summary


async def approve_order(
    session: AsyncSession,
    user_id: UUID,
    confirmation_id: str | None,
    settings: Settings,
) -> AdditionalApproval:
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        record, _, summary = await _revalidate_checkout(
            session, user, confirmation_id, settings
        )
        require_unused_confirmation(record, utc_now())
        if not summary.additional_confirmation_required:
            raise CommerceError(
                "APPROVAL_NOT_REQUIRED",
                "Use the preview confirmation to place this order after approval.",
            )
        return AdditionalApproval(
            confirmation_id=confirmation_id,
            approval_id=issue_additional_approval(record),
            expires_at=record.expires_at,
        )


def _order_view(order: Order, now: datetime) -> OrderView:
    delivery = DeliveryDetails.model_validate(order.delivery)
    history = status_history(order, now)
    return OrderView(
        id=order.id,
        restaurant_id=order.restaurant_id,
        restaurant_name=order.restaurant_name,
        items=[
            LineItem(
                dish_id=item.dish_id,
                name=item.name,
                quantity=item.quantity,
                unit_price=item.unit_price,
                line_total=item.quantity * item.unit_price,
            )
            for item in order.items
        ],
        subtotal=order.subtotal,
        total=order.total,
        delivery=delivery,
        eta=DeliveryETA(
            minutes=order.eta_minutes, uses_city_center=delivery.uses_city_center
        ),
        status=history[-1].status,
        status_history=history,
        created_at=order.created_at,
        updated_at=max(order.updated_at, history[-1].at),
        cancelled_at=order.cancelled_at,
        cancellation_reason=order.cancellation_reason,
    )


async def place_order(
    session: AsyncSession,
    user_id: UUID,
    confirmation_id: str | None,
    settings: Settings,
    approval_id: str | None = None,
) -> OrderView:
    async with session.begin():
        user = await require_commerce_user(session, user_id, lock=True)
        record, cart, summary = await _revalidate_checkout(
            session, user, confirmation_id, settings
        )
        now = utc_now()
        require_unused_confirmation(record, now)
        if summary.additional_confirmation_required and not has_additional_approval(
            record, approval_id
        ):
            code = (
                "BUDGET_EXCEEDED"
                if summary.budget.exceeds_budget
                else "ADDITIONAL_CONFIRMATION_REQUIRED"
            )
            raise CommerceError(
                code,
                "Review the total and obtain separate approval for this checkout.",
                budget=summary.budget.model_dump(),
                total=summary.total,
                warnings=summary.warnings,
            )
        order = Order(
            user_id=user_id,
            restaurant_id=summary.restaurant.id,
            restaurant_name=summary.restaurant.name,
            confirmation_digest=record.digest,
            status=OrderStatus.PLACED,
            subtotal=summary.subtotal,
            total=summary.total,
            delivery=summary.delivery.model_dump(),
            eta_minutes=summary.eta.minutes,
            simulation_step_seconds=settings.order_simulation_step_seconds,
            created_at=now,
            updated_at=now,
            items=[
                OrderItem(
                    dish_id=item.dish_id,
                    name=item.name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                )
                for item in summary.items
            ],
        )
        session.add(order)
        record.consumed_at = now
        await clear_cart_items(session, cart)
        await session.flush()
        return _order_view(order, now)


async def _owned_order(
    session: AsyncSession, user_id: UUID, order_id: UUID, *, lock: bool = False
) -> Order:
    order = await find_order(session, user_id, order_id, lock=lock)
    if order is None:
        raise CommerceError(
            "ORDER_NOT_FOUND", "Choose an order from your order history."
        )
    return order


async def get_order(session: AsyncSession, user_id: UUID, order_id: UUID) -> OrderView:
    await require_commerce_user(session, user_id)
    return _order_view(await _owned_order(session, user_id, order_id), utc_now())


async def list_orders(
    session: AsyncSession, user_id: UUID, page: PageQuery
) -> OrderPage:
    await require_commerce_user(session, user_id)
    orders = await find_orders(session, user_id, page)
    now = utc_now()
    return OrderPage(
        items=[_order_view(order, now) for order in orders[: page.limit]],
        limit=page.limit,
        offset=page.offset,
        has_more=len(orders) > page.limit,
    )


async def cancel_order(
    session: AsyncSession, user_id: UUID, order_id: UUID, reason: str | None = None
) -> OrderView:
    async with session.begin():
        await require_commerce_user(session, user_id, lock=True)
        order = await _owned_order(session, user_id, order_id, lock=True)
        now = utc_now()
        state = status_history(order, now)[-1].status
        if state == OrderStatus.CANCELLED:
            return _order_view(order, now)
        if not cancellation_eligible(state):
            raise CommerceError(
                "CANCELLATION_UNAVAILABLE",
                "Orders can only be cancelled before dispatch.",
            )
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = now
        order.updated_at = now
        order.cancellation_reason = reason
        return _order_view(order, now)
