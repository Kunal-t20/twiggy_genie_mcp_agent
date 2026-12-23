from typing import get_args

from pydantic import TypeAdapter, ValidationError

from app.core.commerce_errors import CommerceError
from app.schemas.user import Allergens, AllergenValue

ALLERGEN_VALUES = get_args(AllergenValue)
_user_allergens = TypeAdapter(Allergens)


def safe_user_allergens(values: list[str]) -> tuple[str, ...]:
    try:
        return tuple(_user_allergens.validate_python(values, strict=True))
    except ValidationError:
        raise CommerceError(
            "SAFETY_DATA_UNAVAILABLE",
            "Update your allergy profile before choosing dishes.",
        ) from None


def check_allergens(forbidden: tuple[str, ...], allergens: list[str]) -> None:
    # The catalog contains canonical allergen values. Reject unknown or unclassified data.
    if not isinstance(allergens, list) or any(
        value not in ALLERGEN_VALUES for value in allergens
    ):
        raise CommerceError(
            "SAFETY_DATA_UNAVAILABLE", "The dish's allergen information is unavailable."
        )
    found = sorted(set(forbidden).intersection(allergens))
    if found:
        raise CommerceError(
            "ALLERGEN_VIOLATION",
            f"Choose a dish without {', '.join(found)}.",
            allergens=found,
        )
