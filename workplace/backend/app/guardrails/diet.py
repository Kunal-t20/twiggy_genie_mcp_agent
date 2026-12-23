from app.core.commerce_errors import CommerceError

DIET_DISH_TYPES = {
    "veg": ("veg",),
    "jain": ("veg",),
    "eggetarian": ("veg", "egg"),
    "nonveg": ("veg", "egg", "nonveg"),
}
DISH_TYPES = DIET_DISH_TYPES["nonveg"]


def allowed_dish_types(diet: str) -> tuple[str, ...]:
    if diet not in DIET_DISH_TYPES:
        raise CommerceError(
            "SAFETY_DATA_UNAVAILABLE",
            "Set a supported dietary preference before ordering.",
        )
    return DIET_DISH_TYPES[diet]


def check_diet(diet: str, veg_type: str, jain_friendly: bool) -> None:
    allowed = allowed_dish_types(diet)
    if veg_type not in DISH_TYPES or type(jain_friendly) is not bool:
        raise CommerceError(
            "SAFETY_DATA_UNAVAILABLE",
            "The dish's dietary classification is unavailable.",
        )
    if veg_type not in allowed or (diet == "jain" and not jain_friendly):
        raise CommerceError(
            "DIETARY_VIOLATION",
            f"Choose a dish compatible with your {diet} preference.",
        )
