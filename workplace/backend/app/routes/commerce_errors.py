from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.commerce_errors import CommerceError

_STATUS = {
    "ACCOUNT_UNAVAILABLE": 401,
    "RESTAURANT_NOT_FOUND": 404,
    "DISH_NOT_FOUND": 404,
    "ORDER_NOT_FOUND": 404,
    "INVALID_CONFIRMATION": 404,
    "CONFIRMATION_EXPIRED": 410,
    "DIETARY_VIOLATION": 422,
    "ALLERGEN_VIOLATION": 422,
    "ALLERGY_CLARIFICATION_REQUIRED": 422,
    "SAFETY_DATA_UNAVAILABLE": 422,
    "INVALID_QUANTITY": 422,
    "INVALID_BUDGET": 422,
    "INVALID_REQUEST": 422,
    "DELIVERY_LOCATION_UNAVAILABLE": 422,
}


async def commerce_error(_request: Request, error: CommerceError) -> JSONResponse:
    return JSONResponse(
        status_code=_STATUS.get(error.code, 409),
        content={
            "detail": {"code": error.code, "message": error.message, **error.context}
        },
        headers={"WWW-Authenticate": "Bearer"}
        if error.code == "ACCOUNT_UNAVAILABLE"
        else None,
    )
