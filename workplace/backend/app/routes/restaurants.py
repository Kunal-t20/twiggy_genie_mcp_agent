from typing import Annotated

from fastapi import APIRouter, Query

from app.core.dependencies import AppSettings, CurrentUser, DatabaseSession
from app.schemas.dish import RestaurantMatch, RestaurantMenu
from app.schemas.restaurant import MenuFilters, Page, RestaurantFilters
from app.services.restaurant_service import get_menu, search_restaurants

router = APIRouter(prefix="/api/restaurants", tags=["Restaurants"])


@router.get("")
async def restaurants(
    filters: Annotated[RestaurantFilters, Query()],
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
) -> Page[RestaurantMatch]:
    return await search_restaurants(session, user.id, filters, settings)


@router.get("/{restaurant_id}/menu")
async def menu(
    restaurant_id: str,
    filters: Annotated[MenuFilters, Query()],
    user: CurrentUser,
    session: DatabaseSession,
    settings: AppSettings,
) -> RestaurantMenu:
    return await get_menu(session, user.id, restaurant_id, filters, settings)
