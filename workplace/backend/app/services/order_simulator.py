from datetime import UTC, datetime, timedelta

from app.models import Order
from app.models.order import OrderStatus
from app.schemas.order import StatusEvent

_SEQUENCE = (
    OrderStatus.PLACED,
    OrderStatus.ACCEPTED,
    OrderStatus.PREPARING,
    OrderStatus.OUT_FOR_DELIVERY,
    OrderStatus.DELIVERED,
)


def cancellation_eligible(status: OrderStatus) -> bool:
    return status in (OrderStatus.PLACED, OrderStatus.ACCEPTED, OrderStatus.PREPARING)


def utc_now() -> datetime:
    return datetime.now(UTC)


def status_history(order: Order, now: datetime) -> list[StatusEvent]:
    cutoff = now if order.cancelled_at is None else min(now, order.cancelled_at)
    events = [StatusEvent(status=OrderStatus.PLACED, at=order.created_at)]
    for step, status in enumerate(_SEQUENCE[1:], start=1):
        at = order.created_at + timedelta(seconds=step * order.simulation_step_seconds)
        if at > cutoff:
            break
        events.append(StatusEvent(status=status, at=at))

    if order.cancelled_at is not None and order.cancelled_at <= now:
        events.append(StatusEvent(status=OrderStatus.CANCELLED, at=order.cancelled_at))
    return events
