from math import ceil
from time import monotonic

from fastapi import APIRouter, HTTPException, Request, Response

from app.core.dependencies import AppSettings, DatabaseSession
from app.schemas.auth import EvaluationTokenRequest, EvaluationTokenResponse
from app.services.auth_service import create_evaluation_token

router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


@router.post("/token")
async def evaluation_token(
    request: EvaluationTokenRequest,
    response: Response,
    http_request: Request,
    session: DatabaseSession,
    settings: AppSettings,
) -> EvaluationTokenResponse:
    limit = settings.eval_token_requests_per_minute
    if limit:
        # A single worker owns the rolling window. The section before the
        # first await is atomic on its event loop and never trusts client headers.
        requests = http_request.app.state.eval_token_requests
        now = monotonic()
        while requests and requests[0] <= now - 60:
            requests.popleft()
        if len(requests) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Too many evaluation token requests. Try again shortly.",
                headers={
                    "Retry-After": str(ceil(requests[0] + 60 - now)),
                    "Cache-Control": "no-store",
                },
            )
        requests.append(now)
    token = await create_evaluation_token(session, request, settings)
    response.headers["Cache-Control"] = "no-store"
    return EvaluationTokenResponse(token=token)
