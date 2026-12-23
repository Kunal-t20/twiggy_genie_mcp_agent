from app.core.commerce_errors import CommerceError
from app.schemas.cart import BudgetInfo

HIGH_VALUE_THRESHOLD = 2_000


def check_budget(
    default_budget: int, requested_budget: int | None, total: int
) -> BudgetInfo:
    if type(default_budget) is not int or default_budget <= 0:
        raise CommerceError(
            "INVALID_BUDGET", "Set a positive default budget in your profile."
        )
    if requested_budget is not None and (
        type(requested_budget) is not int or requested_budget <= 0
    ):
        raise CommerceError(
            "INVALID_BUDGET", "Use a positive integer budget in rupees."
        )
    effective = (
        min(default_budget, requested_budget)
        if requested_budget is not None
        else default_budget
    )
    return BudgetInfo(
        default_budget=default_budget,
        requested_budget=requested_budget,
        effective_budget=effective,
        exceeds_budget=total > effective,
        over_by=max(0, total - effective),
    )
