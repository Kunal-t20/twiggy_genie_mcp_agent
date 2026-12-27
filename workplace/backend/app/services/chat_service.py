import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from anyio import CancelScope
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.execution import Execution, TurnFailure
from app.agent.journal import TurnJournal, TurnLost
from app.agent.mcp_client import ToolFailure, connect_mcp
from app.agent.policies import (
    Intent,
    approval_decision,
    interpret,
    redact,
    update_constraints,
)
from app.agent.prompts import SOCIAL_REPLIES
from app.agent.state import AgentState, Memory, PendingCheckout
from app.agent.streaming import Event
from app.core.commerce_errors import CommerceError
from app.core.config import Settings
from app.guardrails.allergy_language import allergy_clarification
from app.models import User
from app.models.conversation import Conversation, ConversationMessage
from app.repositories.cart_repository import cart_lines, find_cart
from app.repositories.conversation_repository import (
    claim_conversation,
    messages_for,
    owned_conversation,
)
from app.repositories.restaurant_repository import catalog_cuisines
from app.schemas.chat import (
    ApprovalRequest,
    ConversationDetail,
    ConversationSummary,
    MessageRequest,
    MessageView,
    TurnMetrics,
)
from app.services.cart_service import get_cart
from app.services.ordering_safety import unresolved_allergy_conversations
from app.services.user_service import require_commerce_user

logger = logging.getLogger(__name__)


class ConversationUnavailable(Exception):
    pass


class ConversationBusy(Exception):
    pass


@dataclass
class Turn:
    journal: TurnJournal
    user_message_id: int
    message: str
    history: list[AIMessage | HumanMessage]
    profile: dict[str, Any]
    token: str
    approval_ref: UUID | None
    decision: str | None
    approval_action: bool
    baseline: Memory
    intent: Intent
    invalidated: bool
    safety_changed: bool
    allergy_holds: tuple[UUID, ...]


async def create_conversation(
    session: AsyncSession, user_id: UUID
) -> ConversationSummary:
    async with session.begin():
        conversation = Conversation(user_id=user_id)
        session.add(conversation)
        await session.flush()
        return ConversationSummary.model_validate(conversation)


async def list_conversations(
    session: AsyncSession, user_id: UUID, limit: int, offset: int
) -> list[ConversationSummary]:
    query = (
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return [
        ConversationSummary.model_validate(row)
        for row in (await session.scalars(query)).all()
    ]


async def conversation_detail(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID,
    limit: int,
    before: int | None,
) -> ConversationDetail:
    row = await owned_conversation(session, user_id, conversation_id)
    if row is None:
        raise ConversationUnavailable
    pending = (
        PendingCheckout.model_validate(row.pending_checkout)
        if row.pending_checkout
        else None
    )
    history = await messages_for(session, conversation_id, limit, before=before)
    return ConversationDetail(
        **ConversationSummary.model_validate(row).model_dump(),
        messages=[MessageView.model_validate(message) for message in history],
        pending_checkout=pending.display()
        if pending and pending.expires_at > datetime.now(UTC)
        else None,
    )


async def start_turn(
    sessions: async_sessionmaker[AsyncSession],
    settings: Settings,
    user: User,
    conversation_id: UUID,
    request: MessageRequest | ApprovalRequest,
    token: str,
) -> Turn:
    lease = uuid4()
    approval_action = isinstance(request, ApprovalRequest)
    if approval_action:
        text = (
            "Approve the displayed checkout."
            if request.decision == "approve"
            else "Decline the displayed checkout."
        )
        decision = request.decision
    else:
        secret = (
            settings.genie_api_key.get_secret_value()
            if settings.genie_api_key
            else None
        )
        text = redact(request.message, token, secret)
        decision = approval_decision(text)
    async with sessions.begin() as session:
        user = await require_commerce_user(session, user.id, lock=True)
        row = await claim_conversation(
            session,
            user.id,
            conversation_id,
            lease,
            int(settings.genie_turn_timeout) + 15,
        )
        if row is None:
            if await owned_conversation(session, user.id, conversation_id) is None:
                raise ConversationUnavailable
            raise ConversationBusy
        memory = Memory.model_validate(row.context)
        pending = (
            PendingCheckout.model_validate(row.pending_checkout)
            if row.pending_checkout
            else None
        )
        if not approval_action and request.approval_id is None and pending is None:
            decision = None
        baseline = memory.model_copy(deep=True)
        intent = interpret(text)
        changed = False
        if not (approval_action or decision or request.approval_id):
            if intent.action == "reset_ordering_safety":
                if not await unresolved_allergy_conversations(session, user.id):
                    if await cart_lines(session, user.id):
                        raise CommerceError(
                            "CART_NOT_EMPTY",
                            "Review and clear the cart before resetting these ordering restrictions.",
                        )
                    memory = Memory(last_order_id=memory.last_order_id)
                    changed = True
            else:
                cuisines = await catalog_cuisines(session) if not intent.direct else ()
                changed = update_constraints(
                    memory,
                    text,
                    user.dietary_preference,
                    cuisines,
                    allow_diet=intent.action != "clarify_diet",
                )
        safety_changed = (
            baseline.limits.diet != memory.limits.diet
            or baseline.limits.exclude_allergens != memory.limits.exclude_allergens
            or baseline.allergy_unresolved != memory.allergy_unresolved
        )
        invalidated = changed and pending is not None
        if changed:
            row.context = memory.model_dump(mode="json")
            row.pending_checkout = None
            pending = None
        if safety_changed:
            cart = await find_cart(session, user.id)
            if cart is not None:
                cart.version += 1
        history = await messages_for(session, conversation_id, 16, include_tools=False)
        user_message = ConversationMessage(
            conversation_id=conversation_id, role="user", content=text
        )
        session.add(user_message)
        await session.flush()
        user_message_id = user_message.id
        allergy_holds = await unresolved_allergy_conversations(session, user.id)
    messages = [
        HumanMessage(content=message.content)
        if message.role == "user"
        else AIMessage(content=message.content)
        for message in history
    ]
    return Turn(
        TurnJournal(
            sessions,
            conversation_id,
            user.id,
            lease,
            memory,
            pending,
            row.uncertain_tool,
        ),
        user_message_id,
        text,
        [*messages, HumanMessage(content=text)],
        {
            "diet": user.dietary_preference,
            "allergens": user.allergens,
            "city": user.city,
            "default_budget": user.default_budget,
        },
        token,
        request.approval_id,
        decision,
        approval_action,
        baseline,
        intent,
        invalidated,
        safety_changed,
        allergy_holds,
    )


def _allergy_hold_blocks(turn: Turn) -> bool:
    action = turn.intent.action
    return (
        bool(turn.allergy_holds)
        and not turn.intent.secret_request
        and (
            turn.decision == "approve"
            or turn.decision != "decline"
            and action not in SOCIAL_REPLIES
            and action
            not in {
                "view_cart",
                "remove_cart_item",
                "clear_cart",
                "track_order",
                "cancel_order",
            }
        )
    )


def _needs_mcp(turn: Turn) -> bool:
    if turn.intent.secret_request:
        return False
    if turn.journal.uncertain:
        return True
    if turn.decision == "decline" and (
        turn.approval_ref is not None or turn.journal.pending is not None
    ):
        return False
    action = turn.intent.action
    if action is None and turn.journal.memory.cuisine_unsupported:
        return False
    return not (action in SOCIAL_REPLIES or action == "reset_ordering_safety")


async def _invoke_agent(
    turn: Turn,
    settings: Settings,
    provider: Any,
    emit,
    initial: AgentState,
    metrics: TurnMetrics,
) -> AgentState:
    from app.agent.graph import graph

    async with asyncio.timeout(settings.genie_turn_timeout):
        if not _needs_mcp(turn):
            context = Execution(
                settings,
                turn.journal,
                None,
                provider,
                emit,
                turn.message,
                turn.intent,
                turn.profile,
                turn.baseline,
                turn.approval_ref,
                turn.decision,
                metrics,
            )
            return await graph.ainvoke(
                initial,
                config={"recursion_limit": settings.genie_max_graph_steps},
                context=context,
            )
        async with connect_mcp(settings, turn.token) as mcp:
            context = Execution(
                settings,
                turn.journal,
                mcp,
                provider,
                emit,
                turn.message,
                turn.intent,
                turn.profile,
                turn.baseline,
                turn.approval_ref,
                turn.decision,
                metrics,
            )
            return await graph.ainvoke(
                initial,
                config={"recursion_limit": settings.genie_max_graph_steps},
                context=context,
            )


async def _run_turn(
    turn: Turn, settings: Settings, provider: Any, queue: asyncio.Queue[Event | None]
) -> None:
    started = time.perf_counter()
    journal = turn.journal
    metrics = TurnMetrics()
    succeeded = False

    async def emit(kind: str, **payload: Any):
        await queue.put((kind, payload))

    try:
        await emit(
            "message_start",
            conversation_id=str(journal.conversation_id),
            turn_id=str(journal.lease_id),
            user_message_id=turn.user_message_id,
        )
        text = ""
        result: AgentState = {}
        try:
            baseline, intent = turn.baseline, turn.intent
            if turn.invalidated:
                await emit("approval_invalidated", reason="constraints_changed")
            if turn.safety_changed:
                async with journal.sessions() as session:
                    checked_cart = await get_cart(session, journal.user_id)
                await emit("cart_updated", cart=checked_cart.model_dump(mode="json"))
                if checked_cart.issues:
                    await emit(
                        "guardrail",
                        code="CART_SAFETY_CONFLICT",
                        message="The cart contains items that conflict with your ordering restrictions. Review and remove the flagged items before checkout.",
                    )
            initial: AgentState = {
                "conversation_id": str(journal.conversation_id),
                "messages": turn.history,
                "intent": intent.action or "discover",
                "constraints": journal.memory.limits.model_dump(),
                "selected_dishes": [dish.id for dish in baseline.choices],
                "pending_clarification": baseline.pending_clarification,
            }
            if _allergy_hold_blocks(turn):
                earlier = (
                    () if journal.memory.allergy_unresolved else turn.allergy_holds
                )
                raise TurnFailure(
                    "ALLERGY_CLARIFICATION_REQUIRED",
                    allergy_clarification(earlier, reply=turn.message),
                )
            if (
                baseline.allergy_unresolved
                and not journal.memory.allergy_unresolved
                and intent.action is None
            ):
                result = {
                    "final_response": "I recorded your clarification. Your saved diet and confirmed exclusions still apply. What would you like me to look for?"
                }
            else:
                result = await _invoke_agent(
                    turn, settings, provider, emit, initial, metrics
                )
            text = result.get("final_response") or "What would you like me to look for?"
            succeeded = not result.get("error")
        except Exception as error:  # noqa: BLE001 - Provider and MCP exceptions must never reach SSE.
            if isinstance(error, TurnFailure | ToolFailure):
                code, text = error.code, str(error)
            elif journal.uncertain:
                code, text = (
                    "MCP_UNAVAILABLE",
                    "I could not verify the commerce response. I will reconcile the cart before another write.",
                )
            elif isinstance(error, ImportError):
                code, text = (
                    "AGENT_RUNTIME_UNAVAILABLE",
                    "The LangGraph runtime is unavailable on this host.",
                )
            elif (
                isinstance(error, TimeoutError)
                or type(error).__name__ == "GraphRecursionError"
            ):
                code, text = (
                    "TURN_LIMIT",
                    "I reached the time or step limit. Review the cart or order before retrying.",
                )
            elif isinstance(error, TurnLost):
                code, text = "CONVERSATION_BUSY", "This turn is no longer active."
            else:
                logger.warning("Genie turn failed (%s)", type(error).__name__)
                code, text = (
                    "AGENT_UNAVAILABLE",
                    "I could not complete this request. Check the commerce connection and retry.",
                )
            await emit("error", code=code, message=text)

        secret = (
            settings.genie_api_key.get_secret_value()
            if settings.genie_api_key
            else None
        )
        text = redact(text, turn.token, secret)
        metrics.latency_ms = round((time.perf_counter() - started) * 1000)
        input_price, output_price = (
            settings.genie_input_usd_per_million,
            settings.genie_output_usd_per_million,
        )
        if (
            input_price is not None
            and output_price is not None
            and (metrics.input_tokens or metrics.output_tokens)
        ):
            metrics.estimated_cost_usd = round(
                (
                    input_price * metrics.input_tokens
                    + output_price * metrics.output_tokens
                )
                / 1_000_000,
                8,
            )
        details: dict[str, Any] = {"metrics": metrics.model_dump()}
        if recommendations := result.get("recommendations"):
            details["recommendations"] = recommendations
        assistant_message_id = await journal.save("assistant", text, **details)
        chunks = result.get("model_text", [])
        if chunks and "".join(chunks) == text:
            for chunk in chunks:
                await emit("text_delta", text=chunk)
        else:
            await emit("text_delta", text=text)
        await emit(
            "message_end",
            status="completed" if succeeded else "error",
            metrics=metrics.model_dump(),
            assistant_message_id=assistant_message_id,
        )
    except asyncio.CancelledError:
        raise
    except Exception as error:  # noqa: BLE001 - Keep persistence errors out of the stream.
        logger.warning("Genie could not finalize turn (%s)", type(error).__name__)
        await emit(
            "error",
            code="TURN_PERSISTENCE_ERROR",
            message="The turn could not be saved. Review current commerce state.",
        )
        await emit("message_end", status="error", metrics=metrics.model_dump())
    finally:
        with CancelScope(shield=True):
            try:
                async with asyncio.timeout(5):
                    await journal.release()
            except Exception as error:  # noqa: BLE001 - The bounded lease expires if cleanup fails.
                logger.warning(
                    "Genie could not release the turn lease (%s)", type(error).__name__
                )
    await queue.put(None)


async def stream_turn(
    turn: Turn, settings: Settings, provider: Any
) -> AsyncIterator[Event]:
    queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=32)
    worker = asyncio.create_task(_run_turn(turn, settings, provider, queue))
    try:
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=10)
            except TimeoutError:
                yield "heartbeat", {}
                continue
            if event is None:
                break
            yield event
    finally:
        if not worker.done():
            worker.cancel()
        with CancelScope(shield=True):
            await asyncio.gather(worker, return_exceptions=True)
