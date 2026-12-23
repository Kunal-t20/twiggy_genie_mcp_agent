from fastapi import APIRouter, Response

from app.core.dependencies import AppSettings, DatabaseSession
from app.schemas.auth import EvaluationTokenRequest, EvaluationTokenResponse
from app.services.auth_service import create_evaluation_token

router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


@router.post("/token")
async def evaluation_token(
    request: EvaluationTokenRequest,
    response: Response,
    session: DatabaseSession,
    settings: AppSettings,
) -> EvaluationTokenResponse:
    token = await create_evaluation_token(session, request, settings)
    response.headers["Cache-Control"] = "no-store"
    return EvaluationTokenResponse(token=token)
