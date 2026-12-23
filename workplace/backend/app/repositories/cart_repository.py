from uuid import UUID

from sqlalchemy import Row, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Cart, CartItem, Dish, Restaurant

type CartLine = Row[tuple[CartItem, Dish, Restaurant]]


async def find_cart(session: AsyncSession, user_id: UUID) -> Cart | None:
    return await session.get(Cart, user_id, populate_existing=True)


async def cart_lines(
    session: AsyncSession, user_id: UUID, *, lock_catalog: bool = False
) -> list[CartLine]:
    statement = (
        select(CartItem, Dish, Restaurant)
        .join(Dish, CartItem.dish_id == Dish.id)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(CartItem.user_id == user_id)
        .order_by(Dish.id)
    )
    if lock_catalog:
        statement = statement.with_for_update(read=True, of=(Dish, Restaurant))
    return list((await session.execute(statement)).all())


async def clear_cart_items(session: AsyncSession, cart: Cart) -> None:
    await session.execute(delete(CartItem).where(CartItem.user_id == cart.user_id))
    cart.version += 1
