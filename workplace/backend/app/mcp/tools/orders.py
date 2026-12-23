from app.mcp.context import ToolContext, ToolSpec
from app.mcp.schemas import (
    CancelOrderInput,
    PlaceOrderInput,
    TrackedOrder,
    TrackOrderInput,
)
from app.schemas.cart import CheckoutRequest
from app.schemas.order import OrderPreview, OrderView
from app.services import order_service
from app.services.order_simulator import cancellation_eligible


async def preview_order(
    context: ToolContext, arguments: CheckoutRequest
) -> OrderPreview:
    return await order_service.preview_order(
        context.session,
        context.user_id,
        context.settings,
        arguments.budget,
        limits=arguments.constraints,
    )


async def place_order(context: ToolContext, arguments: PlaceOrderInput) -> OrderView:
    return await order_service.place_order(
        context.session,
        context.user_id,
        arguments.confirmation_id,
        context.settings,
        arguments.approval_id,
    )


async def track_order(context: ToolContext, arguments: TrackOrderInput) -> TrackedOrder:
    order = await order_service.get_order(
        context.session, context.user_id, arguments.order_id
    )
    return TrackedOrder(
        **order.model_dump(), cancellation_eligible=cancellation_eligible(order.status)
    )


async def cancel_order(context: ToolContext, arguments: CancelOrderInput) -> OrderView:
    return await order_service.cancel_order(
        context.session, context.user_id, arguments.order_id, arguments.reason
    )


ORDER_TOOLS = (
    ToolSpec(
        "preview_order",
        "Preview checkout and create its expiring confirmation ID. Present this preview to the human and wait for explicit approval before placement.",
        CheckoutRequest,
        OrderPreview,
        preview_order,
    ),
    ToolSpec(
        "place_order",
        "Place the previewed order only after explicit human approval. High-value or over-budget orders also require a separate human-approved approval_id.",
        PlaceOrderInput,
        OrderView,
        place_order,
    ),
    ToolSpec(
        "track_order",
        "Track your order status, ETA, status history, and cancellation eligibility.",
        TrackOrderInput,
        TrackedOrder,
        track_order,
        read_only=True,
    ),
    ToolSpec(
        "cancel_order",
        "Cancel one of your orders before dispatch.",
        CancelOrderInput,
        OrderView,
        cancel_order,
    ),
)
