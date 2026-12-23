from app.mcp.context import ToolContext, ToolSpec
from app.mcp.schemas import RemoveCartInput, UpdateCartInput
from app.schemas.cart import AddCartItem, BudgetQuery, CartView
from app.services import cart_service


async def add_to_cart(context: ToolContext, arguments: AddCartItem) -> CartView:
    return await cart_service.add_item(
        context.session,
        context.user_id,
        arguments.dish_id,
        arguments.quantity,
        arguments.budget,
        limits=arguments.constraints,
        settings=context.settings,
    )


async def view_cart(context: ToolContext, arguments: BudgetQuery) -> CartView:
    return await cart_service.get_cart(
        context.session, context.user_id, arguments.budget
    )


async def update_cart_item(
    context: ToolContext, arguments: UpdateCartInput
) -> CartView:
    return await cart_service.update_item(
        context.session,
        context.user_id,
        arguments.dish_id,
        arguments.quantity,
        arguments.budget,
        limits=arguments.constraints,
        settings=context.settings,
    )


async def remove_cart_item(
    context: ToolContext, arguments: RemoveCartInput
) -> CartView:
    return await cart_service.remove_item(
        context.session, context.user_id, arguments.dish_id, arguments.budget
    )


async def clear_cart(context: ToolContext, arguments: BudgetQuery) -> CartView:
    return await cart_service.clear_cart(
        context.session, context.user_id, arguments.budget
    )


CART_TOOLS = (
    ToolSpec(
        "add_to_cart",
        "Add a positive quantity of a compatible dish to your cart.",
        AddCartItem,
        CartView,
        add_to_cart,
    ),
    ToolSpec(
        "view_cart",
        "Show your cart contents, totals, budget, and safety issues.",
        BudgetQuery,
        CartView,
        view_cart,
        read_only=True,
    ),
    ToolSpec(
        "update_cart_item",
        "Replace the quantity of a dish already in your cart.",
        UpdateCartInput,
        CartView,
        update_cart_item,
    ),
    ToolSpec(
        "remove_cart_item",
        "Remove one dish line from your cart.",
        RemoveCartInput,
        CartView,
        remove_cart_item,
    ),
    ToolSpec(
        "clear_cart",
        "Remove all items from your cart.",
        BudgetQuery,
        CartView,
        clear_cart,
    ),
)
