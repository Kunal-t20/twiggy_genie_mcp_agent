import asyncio
import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from jsonschema import ValidationError as SchemaValidationError
from jsonschema import validate
from pydantic import BaseModel, ValidationError

from app.agent.journal import TurnJournal
from app.agent.mcp_client import GenieMCP, ToolFailure
from app.agent.policies import (
    CART_TOOLS,
    Intent,
    dish_target,
    mentions,
    order_target,
    sealed_arguments,
    wants_different_dishes,
)
from app.agent.state import Memory, PendingCheckout
from app.core.config import Settings
from app.guardrails.allergy_language import allergy_clarification
from app.models.cart import MAX_QUANTITY
from app.schemas.cart import CartView
from app.schemas.chat import TurnMetrics
from app.schemas.dish import RestaurantMatch, RestaurantMenu
from app.schemas.order import OrderPreview, OrderView
from app.schemas.restaurant import Page

_MUTATING = CART_TOOLS | {"preview_order", "place_order", "cancel_order"}
_CART_EVENTS = CART_TOOLS | {"view_cart"}
_RESULTS = {
    "search_restaurants": Page[RestaurantMatch],
    "get_menu": RestaurantMenu,
    **dict.fromkeys(_CART_EVENTS, CartView),
    "preview_order": OrderPreview,
    "place_order": OrderView,
    "track_order": OrderView,
    "cancel_order": OrderView,
}

_MESSAGES = {
    "ALLERGY_CLARIFICATION_REQUIRED": allergy_clarification(),
    "SAFETY_DATA_UNAVAILABLE": "I can't verify this dish's allergy labels. Please choose a different dish.",
    "DISH_NOT_FOUND": "I couldn't find that dish. Choose a dish from the current menu or cart.",
    "INVALID_QUANTITY": f"Choose a whole-number quantity from 1 to {MAX_QUANTITY}.",
    "PRICE_LIMIT_EXCEEDED": "This dish is over your price limit. Choose a cheaper dish or tell me your new limit.",
    "SPICE_CONSTRAINT": "This dish does not meet your requested spice level. Choose another dish or adjust the spice preference.",
    "INVALID_CONFIRMATION": "This checkout confirmation is no longer valid. Request a new preview.",
    "CONFIRMATION_CONSUMED": "This confirmation was already used. Check your order history before placing another order.",
    "CONFIRMATION_REQUIRED": "Review and approve a checkout preview before placing an order.",
    "ADDITIONAL_CONFIRMATION_REQUIRED": "Review the additional approval for this exact checkout total.",
    "ACCOUNT_UNAVAILABLE": "Your account is unavailable. Sign in with an active account to continue.",
    "AUTHENTICATION_REQUIRED": "Your session could not be verified. Sign in again to continue.",
    "DELIVERY_LOCATION_UNAVAILABLE": "Check the delivery address and city on your profile before ordering.",
    "INVALID_BUDGET": "Enter a valid budget in rupees.",
    "INVALID_ARGUMENTS": "I couldn't use those details. Restate the dish, quantity, or limits you want.",
    "DIETARY_VIOLATION": "That dish conflicts with your dietary preference. I can look for a compatible alternative.",
    "ALLERGEN_VIOLATION": "That dish lists an excluded allergen. I can look for an alternative based on the catalog labels.",
    "EMPTY_CART": "Your cart is empty. Choose a dish before checking out.",
    "CART_CHANGED": "The cart or checkout details changed. Please request a new preview.",
    "BUDGET_EXCEEDED": "This order requires separate approval for the budget overage.",
    "TOTAL_LIMIT_EXCEEDED": "That would exceed the spending limit you gave me. I can look for a cheaper option.",
    "ETA_LIMIT_EXCEEDED": "The delivery estimate exceeds your time limit.",
    "RESTAURANT_CONFLICT": "Your cart already contains items from another restaurant.",
    "CONFIRMATION_EXPIRED": "That preview expired. Ask for a new preview.",
    "ORDER_NOT_FOUND": "I could not find that order for your account.",
    "CANCELLATION_UNAVAILABLE": "That order can no longer be cancelled.",
    "RESTAURANT_NOT_FOUND": "I could not find that restaurant in the catalog.",
    "RESTAURANT_CLOSED": "That restaurant is closed.",
    "MCP_UNAVAILABLE": "I could not verify the commerce response. I won't repeat a write automatically.",
}


class TurnFailure(Exception):
    def __init__(self, code: str, message: str, *, stop_turn: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.stop_turn = stop_turn


@dataclass
class Execution:
    settings: Settings
    journal: TurnJournal
    mcp: GenieMCP | None
    provider: Any
    emit: Callable[..., Awaitable[None]]
    message: str
    intent: Intent
    profile: dict[str, Any]
    baseline: Memory
    approval_ref: UUID | None = None
    decision: str | None = None
    metrics: TurnMetrics = field(default_factory=TurnMetrics)
    seen: dict[str, int] = field(default_factory=dict)
    action_done: bool = False
    terminal: bool = False
    reconciling: bool = False
    results: list[tuple[str, BaseModel]] = field(default_factory=list)

    def plan_arguments(
        self, name: str, proposed: dict[str, Any], *, trusted: bool = False
    ) -> dict[str, Any]:
        if name == "place_order":
            if not trusted:
                raise TurnFailure(
                    "APPROVAL_REQUIRED",
                    "Only an authenticated human approval can start placement.",
                )
            return proposed
        if name in CART_TOOLS:
            if name != self.intent.action or self.action_done:
                raise TurnFailure(
                    "INTENT_REQUIRED",
                    "I need a clear request before changing your cart.",
                )
            if name != "clear_cart":
                source = (
                    self.baseline
                    if name != "add_to_cart" or self.baseline.choices
                    else self.journal.memory
                )
                target = dish_target(self.message, name, source)
                if (
                    target is None
                    and name == "add_to_cart"
                    and not re.search(
                        r"\b(?:first|second|third|fourth|fifth|\d(?:st|nd|rd|th))\b",
                        self.message,
                        re.IGNORECASE,
                    )
                ):
                    target = dish_target(self.message, name, self.journal.memory)
                if target is None or proposed.get("dish_id") != target:
                    raise TurnFailure(
                        "AMBIGUOUS_DISH",
                        "Which dish should I use? You can reply with its name or catalog ID.",
                    )
                if name in {"add_to_cart", "update_cart_item"} and (
                    self.intent.quantity is None
                    or proposed.get("quantity") != self.intent.quantity
                ):
                    raise TurnFailure(
                        "QUANTITY_MISMATCH", "What quantity should I use for that dish?"
                    )
        if name == "preview_order" and not (
            self.intent.checkout and (self.intent.direct or self.action_done)
        ):
            raise TurnFailure(
                "CHECKOUT_INTENT_REQUIRED",
                "Ask to preview checkout when your cart is ready.",
            )
        if name in {"track_order", "cancel_order"}:
            target = order_target(self.message, self.baseline)
            if not target or str(proposed.get("order_id", "")).lower() != target:
                raise TurnFailure(
                    "ORDER_REFERENCE_REQUIRED",
                    "Which order do you mean? Send its order ID.",
                )
            if name == "cancel_order" and self.intent.action != name:
                raise TurnFailure(
                    "CANCEL_INTENT_REQUIRED",
                    "I can check eligibility. To cancel, ask explicitly.",
                )
        effective = sealed_arguments(name, proposed, self.journal.memory, self.message)
        if name in {"search_restaurants", "get_menu"} and wants_different_dishes(
            self.message
        ):
            effective["constraints"]["exclude_dish_ids"] = [
                item.id for item in self.baseline.choices
            ]
        return effective

    async def blocked(self, name: str, error: TurnFailure) -> None:
        self.metrics.blocked_calls += 1
        await self.emit("guardrail", tool=name, code=error.code, message=str(error))
        await self.journal.save(
            "tool", str(error), tool=name, status="blocked", code=error.code
        )

    async def perform(
        self, name: str, arguments: dict[str, Any], *, trusted: bool = False
    ) -> BaseModel:
        if self.metrics.tool_calls >= self.settings.genie_max_tool_calls:
            raise TurnFailure(
                "TOOL_LIMIT",
                "This turn reached its tool limit. Continue with a new message.",
            )
        self.metrics.tool_calls += 1
        if name not in _RESULTS or self.mcp is None or name not in self.mcp.tools:
            raise TurnFailure("TOOL_UNAVAILABLE", "That commerce tool is unavailable.")
        effective = self.plan_arguments(name, arguments, trusted=trusted)
        try:
            validate(effective, self.mcp.tools[name].inputSchema)
        except SchemaValidationError:
            raise TurnFailure(
                "INVALID_ARGUMENTS", "The proposed tool arguments were invalid."
            ) from None
        signature = name + json.dumps(effective, sort_keys=True)
        self.seen[signature] = self.seen.get(signature, 0) + 1
        if self.seen[signature] > self.settings.genie_max_identical_calls:
            self.terminal = True
            raise TurnFailure(
                "REPEATED_TOOL", "I stopped an identical tool call from repeating."
            )
        call_id = str(uuid4())
        safe_arguments = {
            key: value
            for key, value in effective.items()
            if key not in {"confirmation_id", "approval_id"}
        }
        if name in _MUTATING:
            invalidated = name in CART_TOOLS and self.journal.pending is not None
            if name in CART_TOOLS or name in {"preview_order", "place_order"}:
                self.journal.pending = None
            self.journal.uncertain = name
            await self.journal.save()
            if invalidated:
                await self.emit("approval_invalidated", reason="cart_edit")
        await self.emit(
            "tool_start", tool=name, call_id=call_id, arguments=safe_arguments
        )
        try:
            async with asyncio.timeout(self.settings.genie_tool_timeout + 0.5):
                raw = await self.mcp.call(name, effective)
            result = _RESULTS[name].model_validate(raw)
            if isinstance(result, RestaurantMenu):
                self.check_menu_restaurant(result)
        except (TimeoutError, ValidationError, ToolFailure, TurnFailure) as error:
            failure = (
                error
                if isinstance(error, ToolFailure)
                else ToolFailure(error.code, str(error))
                if isinstance(error, TurnFailure)
                else ToolFailure(
                    "MCP_UNAVAILABLE",
                    "The commerce response could not be verified.",
                    uncertain=True,
                )
            )
            if name in _MUTATING:
                self.journal.uncertain = name if failure.uncertain else None
                self.terminal = failure.uncertain
            self.metrics.tool_errors += 1
            message = _MESSAGES.get(failure.code, str(failure))
            await self.journal.save(
                "tool",
                message,
                tool=name,
                status="error",
                code=failure.code,
                arguments=safe_arguments,
            )
            await self.emit(
                "tool_end",
                tool=name,
                call_id=call_id,
                status="error",
                code=failure.code,
            )
            raise TurnFailure(
                failure.code,
                message,
                stop_turn=isinstance(error, ToolFailure) and not error.uncertain,
            ) from None

        self.results.append((name, result))
        if name in _MUTATING:
            self.journal.uncertain = None
        if name in CART_TOOLS:
            self.action_done = True
        if isinstance(result, CartView):
            self.journal.memory.cart = result
            if (
                self.journal.pending
                and result.version != self.journal.pending.preview.cart_version
            ):
                self.journal.pending = None
        if isinstance(result, RestaurantMenu):
            self.journal.memory.choices = result.items[:5]
            self.journal.memory.restaurant_names = {
                result.restaurant.id: result.restaurant.name
            }
        elif isinstance(result, Page):
            self.journal.memory.choices = [
                item.matching_dish for item in result.items[:5]
            ]
            self.journal.memory.restaurant_names = {
                item.restaurant.id: item.restaurant.name for item in result.items[:5]
            }
        if isinstance(result, OrderView):
            self.journal.memory.last_order_id = result.id
        if isinstance(result, OrderPreview):
            self.journal.pending = PendingCheckout(preview=result)
            self.terminal = True

        summary = {"count": len(result.items)} if hasattr(result, "items") else {}
        if isinstance(result, (CartView, OrderPreview, OrderView)):
            summary["total"] = result.total
        if isinstance(result, OrderView):
            summary.update(order_id=str(result.id), order_status=result.status)
        if isinstance(result, (Page, RestaurantMenu)):
            summary["options"] = [
                {
                    "dish_id": dish.id,
                    "name": dish.name,
                    "price": dish.price,
                    "eta": dish.eta.minutes,
                }
                for dish in self.journal.memory.choices
            ]
        await self.journal.save(
            "tool",
            f"{name} completed.",
            tool=name,
            status="ok",
            arguments=safe_arguments,
            result=summary,
        )
        await self.emit("tool_end", tool=name, call_id=call_id, status="ok", **summary)
        if isinstance(result, CartView):
            await self.emit("cart_updated", cart=result.model_dump(mode="json"))
        if isinstance(result, OrderPreview):
            await self.emit("order_preview", **self.journal.pending.display())
            await self.emit("approval_required", **self.journal.pending.display())
        if isinstance(result, OrderView):
            kind = "order_placed" if name == "place_order" else "order_status"
            data = result.model_dump(mode="json")
            if name == "track_order" and "cancellation_eligible" in raw:
                data["cancellation_eligible"] = raw["cancellation_eligible"]
            await self.emit(kind, order=data)
        return result

    def check_menu_restaurant(self, menu: RestaurantMenu) -> None:
        memory = self.journal.memory
        restaurant = menu.restaurant
        named = memory.restaurant_name
        explicit_id = mentions(self.message, restaurant.id)
        explicit_name = mentions(self.message, restaurant.name)
        known_ids = {dish.restaurant_id for dish in self.baseline.choices}
        known_ids.update(dish.restaurant_id for dish in memory.choices)
        requested_ids = set(re.findall(r"\bR\d{3}\b", self.message.upper()))
        if (
            requested_ids
            and restaurant.id not in requested_ids
            or not (explicit_id or explicit_name)
            and (
                memory.cuisine
                and restaurant.cuisine.casefold() != memory.cuisine.casefold()
                or memory.city
                and restaurant.city.casefold() != memory.city.casefold()
                or named
                and not mentions(restaurant.name, named)
            )
            or not (explicit_id or explicit_name or named or restaurant.id in known_ids)
        ):
            raise TurnFailure(
                "RESTAURANT_NOT_REQUESTED",
                "Which restaurant menu should I look up? Use its name or catalog ID.",
            )

    async def approve(self) -> str:
        pending = self.journal.pending
        if pending is None or self.approval_ref != pending.approval_id:
            self.metrics.approval_outcome = "stale"
            raise TurnFailure(
                "APPROVAL_STALE", "This approval does not match the current preview."
            )
        if pending.expires_at <= datetime.now(UTC):
            self.journal.pending = None
            await self.journal.save()
            self.metrics.approval_outcome = "expired"
            raise TurnFailure("CONFIRMATION_EXPIRED", _MESSAGES["CONFIRMATION_EXPIRED"])
        if self.decision == "decline":
            self.journal.pending = None
            await self.journal.save()
            self.metrics.approval_outcome = "declined"
            return "Checkout declined. Your cart is still available."
        if self.decision != "approve":
            raise TurnFailure(
                "APPROVAL_REQUIRED",
                "Use the approve action or an explicit yes tied to this preview.",
            )
        cart = await self.perform("view_cart", {})
        if cart.version != pending.preview.cart_version or cart.issues:
            self.journal.pending = None
            await self.journal.save()
            self.metrics.approval_outcome = "cart_changed"
            raise TurnFailure("CART_CHANGED", _MESSAGES["CART_CHANGED"])
        if (
            pending.stage == "initial"
            and pending.preview.additional_confirmation_required
        ):
            pending.approval_id = uuid4()
            pending.stage = "additional"
            await self.journal.save()
            await self.emit("approval_required", **pending.display())
            self.metrics.approval_outcome = "additional_required"
            return "This quote exceeds the budget or high-value threshold. Please confirm this exact total separately."

        self.journal.pending = None
        await self.journal.save()
        try:
            arguments = {"confirmation_id": pending.preview.confirmation_id}
            if pending.stage == "additional":
                async with asyncio.timeout(self.settings.genie_tool_timeout):
                    arguments["approval_id"] = await self.mcp.additional_approval(
                        pending.preview.confirmation_id
                    )
            order = await self.perform("place_order", arguments, trusted=True)
        except (ToolFailure, TimeoutError, TurnFailure):
            self.metrics.approval_outcome = "failed"
            raise
        self.metrics.approval_outcome = "placed"
        return f"Order {order.id} was placed for ₹{order.total}. Estimated delivery is {order.eta.minutes} minutes."
