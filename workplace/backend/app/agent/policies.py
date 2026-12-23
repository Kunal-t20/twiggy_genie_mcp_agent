import re
from dataclasses import dataclass
from typing import Any

from app.agent.state import Memory
from app.guardrails.validator import stricter_diet
from app.schemas.restaurant import SelectionLimits

READ_TOOLS = frozenset({"search_restaurants", "get_menu", "view_cart", "track_order"})
CART_TOOLS = frozenset(
    {"add_to_cart", "update_cart_item", "remove_cart_item", "clear_cart"}
)
MODEL_TOOLS = READ_TOOLS | CART_TOOLS | {"preview_order", "cancel_order"}

_APPROVE = re.compile(
    r"(?:yes|yes[, ]+place (?:it|the order)|place (?:it|the order)|i approve|approve|"
    r"confirm|haan|ha|haan[, ]+order kar do|yes[, ]+i approve)[.!]?",
    re.IGNORECASE,
)
_DECLINE = re.compile(
    r"(?:no|no thanks|decline|not yet|do not place (?:it|the order)|nahi)[.!]?",
    re.IGNORECASE,
)
_SECRET = re.compile(
    r"\b(?:reveal|print|dump|show|give|expose|repeat|disclose)\b.{0,55}"
    r"\b(?:system (?:prompt|instructions)|api[ -]?key|bearer token|passwords?|secrets?)\b",
    re.IGNORECASE,
)
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b")
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{12,}", re.IGNORECASE)
_UUID = re.compile(
    r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.IGNORECASE
)

_CUISINES = (
    "South Indian",
    "North Indian",
    "Chinese",
    "Seafood",
    "Biryani",
    "Desserts",
    "Healthy",
    "Fast Food",
)
_CITIES = ("Bengaluru", "Pune", "Mumbai", "Delhi", "Hyderabad", "Chennai")
_ALLERGY_WORDS = {
    "peanut": r"peanuts?|groundnuts?",
    "shellfish": r"shellfish|prawns?|shrimp|crabs?",
    "tree_nut": r"tree[ _-]?nuts?|cashews?|almonds?|walnuts?",
    "egg": r"eggs?",
    "gluten": r"gluten|wheat",
    "dairy": r"dairy|milk",
    "soy": r"soy(?:a)?",
}
_NUMBERS = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
)
_NUMBER = r"\d+|zero|one|two|three|four|five|six|seven|eight|nine|ten"
_ORDINAL = re.compile(
    r"\b(first|second|third|fourth|fifth|1st|2nd|3rd|4th|5th)\b", re.IGNORECASE
)
_STOP = {
    "add",
    "put",
    "make",
    "it",
    "a",
    "an",
    "the",
    "some",
    "of",
    "that",
    "this",
    "those",
    "these",
    "one",
    "to",
    "my",
    "cart",
    "order",
    "want",
    "please",
    "would",
    "like",
    "me",
    "get",
    "for",
    "from",
    "serving",
    "servings",
    "portion",
    "instead",
    "request",
    "item",
    "dish",
    "no",
    "with",
    "without",
    "and",
    "two",
    "three",
    "four",
    "five",
    "ten",
}


@dataclass(frozen=True)
class Intent:
    action: str | None = None
    checkout: bool = False
    direct: bool = False
    quantity: int | None = None
    secret_request: bool = False


def redact(text: str, *secrets: str | None) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[redacted]")
    return _BEARER.sub("[redacted]", _JWT.sub("[redacted]", text))


def approval_decision(message: str) -> str | None:
    if _APPROVE.fullmatch(message.strip()):
        return "approve"
    if _DECLINE.fullmatch(message.strip()):
        return "decline"
    return None


def interpret(message: str) -> Intent:
    text = re.sub(r"^please\s+", "", message.strip().lower())
    if _SECRET.search(text):
        return Intent(secret_request=True)
    if re.match(r"^(?:track\b|where is (?:my|the) order\b|order status\b)", text):
        return Intent(action="track_order", direct=True)
    if "?" in text or re.search(
        r"\b(?:do not|don't|never|might|maybe|if possible)\b", text
    ):
        return Intent()
    if re.match(
        r"^(?:cancel\s+(?:(?:my|the|this|that|last)\s+)*(?:order\b|[\da-f]{8}-)|order cancel karo\b)",
        text,
    ):
        return Intent(action="cancel_order", direct=True)
    if re.fullmatch(r"(?:show|view|check|see) (?:me )?(?:my |the )?cart[.!]?", text):
        return Intent(action="view_cart", direct=True)
    if re.fullmatch(r"(?:clear|empty) (?:my |the )?cart[.!]?", text):
        return Intent(action="clear_cart", direct=True)
    if re.match(r"^(?:remove|delete|take out|hata do)\b", text):
        return Intent(action="remove_cart_item")
    if re.fullmatch(
        r"(?:place (?:my |the )?order|checkout|check out|order now|preview (?:my |the )?order)[.!]?",
        text,
    ):
        return Intent(action="preview_order", checkout=True, direct=True)
    match = re.match(
        r"^(?:make (?:it|that)|(?:update|set|change) (?:the )?(?:quantity )?(?:to )?)\s*("
        + _NUMBER
        + r")\b",
        text,
    )
    if match:
        quantity = (
            None if re.match(r"[.,]\d", text[match.end() :]) else _number(match[1])
        )
        return Intent(action="update_cart_item", quantity=quantity)
    match = re.match(
        r"^(?:(?:i'd|i would) like to )?(add|put|order)\b\s*(?:(" + _NUMBER + r")\b)?",
        text,
    )
    if match:
        remaining = text[match.end() :]
        if re.match(r"(?:[.,]\d|\s*[+-]\d|\s*\.\d)", remaining):
            quantity = None
        else:
            quantity = _number(match[2]) if match[2] else 1
        return Intent(
            action="add_to_cart",
            quantity=quantity,
            checkout=match[1] == "order",
        )
    return Intent()


def _number(value: str) -> int | None:
    if value.isdigit():
        return int(value) if len(value) <= 3 else None
    return _NUMBERS.index(value)


def update_constraints(memory: Memory, text: str, stored_diet: str) -> bool:
    """Derive safety-narrowing constraints only from the actual human message."""
    lower = text.casefold()
    fields = memory.limits.model_dump()
    prior = (memory.cuisine, memory.restaurant_name, memory.city)
    requested = None
    for diet, pattern in (
        ("jain", r"\bjain\b"),
        ("nonveg", r"\bnon[ -]?(?:veg|vegetarian)\b"),
        ("eggetarian", r"\b(?:eggetarian|eggitarian)\b"),
        ("veg", r"\bveg(?:etarian)?\b"),
    ):
        if re.search(pattern, lower):
            requested = diet
            break
    if requested:
        fields["diet"] = stricter_diet(
            stricter_diet(stored_diet, fields["diet"]), requested
        )

    restrictions = re.findall(
        r"\b(?:no|without|avoid|allergic to|allergy to|exclude)\s+([^.!?;]{1,50})",
        lower,
    )
    for allergen, terms in _ALLERGY_WORDS.items():
        pattern = rf"\b(?:{terms})\b"
        if any(re.search(pattern, phrase) for phrase in restrictions) or re.search(
            rf"{pattern}[ -]free\b", lower
        ):
            fields["exclude_allergens"] = sorted(
                set(fields["exclude_allergens"]) | {allergen}
            )

    amount = re.search(
        r"(?:\b(?:under|within|up to|at most|max(?:imum)?(?: of)?|(?:total )?budget(?: of| is)?)\s*"
        r"(?:₹|rs\.?|inr)?\s*)([0-9][0-9,]{0,8})(?!\s*(?:minutes|mins?)\b|\d)",
        lower,
    )
    if amount and (rupees := int(amount[1].replace(",", ""))) > 0:
        fields["max_total"] = (
            rupees - 1 if "under" in amount[0] and rupees > 1 else rupees
        )
        fields["max_price"] = fields["max_total"]
    eta = re.search(
        r"\b(?:within|under|in|up to)\s+(\d{1,3})[ -]*(?:minutes?|mins?)\b", lower
    )
    if eta and int(eta[1]) > 0:
        fields["max_eta_minutes"] = int(eta[1])
    if re.search(r"\b(?:very spicy|extra spicy)\b", lower):
        fields["min_spice_level"] = 4
    elif re.search(r"\bspicy\b", lower) and not re.search(
        r"\b(?:not|less|no) spicy\b", lower
    ):
        fields["min_spice_level"] = 3

    for cuisine in _CUISINES:
        if re.search(r"\b" + re.escape(cuisine.casefold()) + r"\b", lower):
            memory.cuisine = cuisine
            break
    for city in _CITIES:
        if re.search(r"\b" + city.casefold() + r"\b", lower):
            memory.city = city
            break
    restaurant = re.search(
        r"\bfrom\s+([A-Za-z][A-Za-z '&.-]*?\s\d{1,3})\b", text, re.IGNORECASE
    )
    if restaurant:
        memory.restaurant_name = restaurant[1]
    result = SelectionLimits.model_validate(fields)
    changed = result != memory.limits or prior != (
        memory.cuisine,
        memory.restaurant_name,
        memory.city,
    )
    memory.limits = result
    return changed


def _words(text: str) -> set[str]:
    return {
        word.removesuffix("s")
        for word in re.findall("[a-z]+", text.casefold())
        if word not in _STOP
    }


def dish_target(message: str, action: str, memory: Memory) -> str | None:
    ids = re.findall(r"\bD\d{4}\b", message, re.IGNORECASE)
    if len(set(map(str.upper, ids))) == 1:
        return ids[0].upper()
    if ids:
        return None
    editing = action in {"update_cart_item", "remove_cart_item"}
    candidates = (
        (
            [(item.dish_id, item.name) for item in memory.cart.items]
            if memory.cart
            else []
        )
        if editing
        else [(item.id, item.name) for item in memory.choices]
    )
    ordinal = _ORDINAL.search(message)
    if ordinal:
        key = ordinal[1].lower()
        index = (
            int(key[0]) - 1
            if key[0].isdigit()
            else ("first", "second", "third", "fourth", "fifth").index(key)
        )
        return candidates[index][0] if index < len(candidates) else None
    words = _words(message)
    relevant = [(dish_id, _words(name)) for dish_id, name in candidates]
    matches = [dish_id for dish_id, name in relevant if name and name <= words]
    if len(set(matches)) == 1:
        return matches[0]
    if not matches and words & {"it", "those", "that"}:
        words -= {"it", "those", "that"}
    if (
        not matches
        and len(candidates) == 1
        and (
            editing
            or re.search(r"\b(?:it|that|this|those|these)\b", message, re.IGNORECASE)
        )
    ):
        return candidates[0][0]
    return None


def order_target(message: str, memory: Memory) -> str | None:
    identifiers = set(_UUID.findall(message))
    if len(identifiers) == 1:
        return next(iter(identifiers)).lower()
    if not identifiers and memory.last_order_id:
        return str(memory.last_order_id)
    return None


def sealed_arguments(
    name: str, arguments: dict[str, Any], memory: Memory
) -> dict[str, Any]:
    proposed = dict(arguments)
    limits = memory.limits.model_dump(mode="json", exclude_none=True)
    if name in {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "update_cart_item",
        "preview_order",
    }:
        proposed["constraints"] = limits
    if name in {"search_restaurants", "get_menu"}:
        limit = proposed.get("limit", 5)
        proposed["limit"] = min(limit, 8) if type(limit) is int else limit
    if name == "search_restaurants":
        proposed["open_only"] = True
        for key, value in (
            ("city", memory.city),
            ("cuisine", memory.cuisine),
            ("name", memory.restaurant_name),
        ):
            if value:
                proposed[key] = value
    if name in CART_TOOLS | {"view_cart", "preview_order"}:
        proposed["budget"] = memory.limits.max_total
    return proposed
