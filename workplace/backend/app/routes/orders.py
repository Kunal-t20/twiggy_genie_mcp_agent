from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response, status

from app.core.dependencies import AppSettings, CurrentUser, DatabaseSession
from app.schemas.cart import CheckoutRequest
from app.schemas.order import (
    AdditionalApproval,
    CancelOrderRequest,
    ConfirmationRequest,
    OrderPage,
    OrderPreview,
    OrderView,
    PlaceOrderRequest,
)
from app.schemas.restaurant import PageQuery
from app.services import order_service

router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("/preview")
async def preview(
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
    response: Response,
    request: CheckoutRequest | None = None,
) -> OrderPreview:
    response.headers["Cache-Control"] = "no-store"
    return await order_service.preview_order(
        session,
        user.id,
        settings,
        request.budget if request else None,
        limits=request.constraints if request else None,
    )


@router.post("/confirm")
async def approve(
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
    response: Response,
    request: ConfirmationRequest | None = None,
) -> AdditionalApproval:
    response.headers["Cache-Control"] = "no-store"
    return await order_service.approve_order(
        session, user.id, request.confirmation_id if request else None, settings
    )


@router.post("/place", status_code=status.HTTP_201_CREATED)
async def place(
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
    request: PlaceOrderRequest | None = None,
) -> OrderView:
    return await order_service.place_order(
        session,
        user.id,
        request.confirmation_id if request else None,
        settings,
        request.approval_id if request else None,
    )


@router.get("")
async def orders(
    page: Annotated[PageQuery, Query()], user: CurrentUser, session: DatabaseSession
) -> OrderPage:
    return await order_service.list_orders(session, user.id, page)


@router.get("/{order_id}")
async def track(
    order_id: UUID, user: CurrentUser, session: DatabaseSession
) -> OrderView:
    return await order_service.get_order(session, user.id, order_id)


@router.post("/{order_id}/cancel")
async def cancel(
    order_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
    request: CancelOrderRequest | None = None,
) -> OrderView:
    return await order_service.cancel_order(
        session, user.id, order_id, request.reason if request else None
    )
