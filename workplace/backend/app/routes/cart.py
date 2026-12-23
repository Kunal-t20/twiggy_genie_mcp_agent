from typing import Annotated

from fastapi import APIRouter, Query

from app.core.dependencies import AppSettings, CurrentUser, DatabaseSession
from app.schemas.cart import AddCartItem, CartBudgetQuery, CartView, ChangeQuantity
from app.services import cart_service

router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.get("")
async def view_cart(
    query: Annotated[CartBudgetQuery, Query()],
    user: CurrentUser,
    session: DatabaseSession,
) -> CartView:
    return await cart_service.get_cart(session, user.id, query.budget)


@router.post("/items")
async def add_item(
    request: AddCartItem,
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
) -> CartView:
    return await cart_service.add_item(
        session,
        user.id,
        request.dish_id,
        request.quantity,
        request.budget,
        limits=request.constraints,
        settings=settings,
    )


@router.patch("/items/{dish_id}")
async def update_item(
    dish_id: str,
    request: ChangeQuantity,
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
) -> CartView:
    return await cart_service.update_item(
        session,
        user.id,
        dish_id,
        request.quantity,
        request.budget,
        limits=request.constraints,
        settings=settings,
    )


@router.delete("/items/{dish_id}")
async def remove_item(
    dish_id: str,
    query: Annotated[CartBudgetQuery, Query()],
    user: CurrentUser,
    session: DatabaseSession,
) -> CartView:
    return await cart_service.remove_item(session, user.id, dish_id, query.budget)


@router.delete("")
async def clear_cart(
    query: Annotated[CartBudgetQuery, Query()],
    user: CurrentUser,
    session: DatabaseSession,
) -> CartView:
    return await cart_service.clear_cart(session, user.id, query.budget)
