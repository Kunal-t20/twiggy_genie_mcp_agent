from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.security.utils import get_authorization_scheme_param
from starlette.responses import StreamingResponse

from app.agent.streaming import encode_sse
from app.core.dependencies import AppSettings, CurrentUser, DatabaseSession
from app.schemas.chat import (
    ApprovalRequest,
    ConversationDetail,
    ConversationSummary,
    MessageRequest,
)
from app.services import chat_service

router = APIRouter(prefix="/api/chat/conversations", tags=["Genie"])


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=404,
        detail={"code": "CONVERSATION_NOT_FOUND", "message": "Conversation not found."},
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create(session: DatabaseSession, user: CurrentUser) -> ConversationSummary:
    return await chat_service.create_conversation(session, user.id)


@router.get("")
async def conversations(
    session: DatabaseSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> list[ConversationSummary]:
    return await chat_service.list_conversations(session, user.id, limit, offset)


@router.get("/{conversation_id}")
async def detail(
    conversation_id: UUID,
    session: DatabaseSession,
    user: CurrentUser,
    limit: Annotated[int, Query(ge=1, le=100)] = 40,
    before: Annotated[int | None, Query(gt=0)] = None,
) -> ConversationDetail:
    try:
        return await chat_service.conversation_detail(
            session, user.id, conversation_id, limit, before
        )
    except chat_service.ConversationUnavailable:
        raise _not_found() from None


async def _stream(
    conversation_id: UUID,
    body: MessageRequest | ApprovalRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
) -> StreamingResponse:
    _, token = get_authorization_scheme_param(request.headers.get("Authorization"))
    try:
        turn = await chat_service.start_turn(
            request.app.state.session_factory,
            settings,
            user,
            conversation_id,
            body,
            token,
        )
    except chat_service.ConversationUnavailable:
        raise _not_found() from None
    except chat_service.ConversationBusy:
        raise HTTPException(
            status_code=409,
            detail={"code": "CONVERSATION_BUSY", "message": "Another turn is running."},
        ) from None
    return StreamingResponse(
        encode_sse(
            chat_service.stream_turn(turn, settings, request.app.state.genie_provider)
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@router.post("/{conversation_id}/messages")
async def message(
    conversation_id: UUID,
    body: MessageRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
) -> StreamingResponse:
    return await _stream(conversation_id, body, request, user, settings)


@router.post("/{conversation_id}/approve")
async def approve(
    conversation_id: UUID,
    body: ApprovalRequest,
    request: Request,
    user: CurrentUser,
    settings: AppSettings,
) -> StreamingResponse:
    return await _stream(conversation_id, body, request, user, settings)
