import re
from dataclasses import dataclass
from typing import Any

from app.agent.state import Memory
from app.guardrails.allergy_language import (
    allergy_declaration,
    confirms_no_additional_allergies,
)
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
_GREETING = re.compile(
    r"(?:hi|hey|hello|hiya|namaste|salaam|good (?:morning|afternoon|evening))"
    r"(?:[ ,]+genie)?"
)
_THANKS = re.compile(
    r"(?:(?:thanks?|thank\s*(?:you|u)|thx|ty|shukriya|dhanyavaad|dhanyavad)"
    r"(?:\s+(?:so much|a lot|genie|for (?:your|the) help))?|got it|okay|ok|cool)"
)
_FAREWELL = re.compile(
    r"bye(?:\s+bye)?|good\s*bye|see you(?:\s+(?:later|soon))?|take care|"
    r"good night|alvida|phir milte hain"
)
_IDENTITY = re.compile(
    r"(?:who|what) are you|(?:who|what) is genie|(?:tell me about|introduce) your ?self|"
    r"tell me about (?:you|u)(?: first)?|"
    r"(?:aap|tum) kaun (?:ho|hain|hai)|apne baare me(?:in)? batao"
)
_CAPABILITIES = re.compile(
    r"what (?:can|do) you do|what can you help(?: me)? with|"
    r"how can you help(?: me)?|can you help me|"
    r"(?:aap|tum) kya kar sakte (?:ho|hain|hai)"
)
_MONEY_LIMIT = re.compile(
    r"\b(?:(?P<item>max(?:imum)?\s+(?:dish|item)\s+price)(?:\s+of)?|"
    r"(?:total\s+)?budget(?:\s+(?:of|is))?|(?P<bound>under|below|less than|no more than|within|up to|at most|max(?:imum)?(?: of)?)|"
    r"(?P<for>for))\s*(?P<currency>₹|rs\.?|inr)?\s*"
    r"(?P<amount>[0-9][0-9,]{0,8})(?![0-9,]|[.][0-9]|\s*[- ]?\s*(?:minutes?|mins?)\b)"
    r"\s*(?P<unit>rupees?|rs\.?|inr)?(?:\s*(?P<each>per\s+(?:dish|item|plate)|each)\b)?"
)
_DIFFERENT = re.compile(
    r"\b(?:something different|different (?:food|dish|dishes|options?))\b"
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

_MEAL_OCCASIONS = {
    "breakfast",
    "brunch",
    "lunch",
    "dinner",
    "snack",
    "snacks",
    "supper",
}
_GENERIC_FOOD_WORDS = _MEAL_OCCASIONS | {
    "a",
    "an",
    "any",
    "another",
    "available",
    "budget",
    "cheap",
    "different",
    "egg",
    "eggetarian",
    "find",
    "food",
    "of",
    "to",
    "at",
    "good",
    "healthy",
    "jain",
    "light",
    "local",
    "me",
    "non-veg",
    "nonveg",
    "order",
    "popular",
    "recommend",
    "safe",
    "show",
    "some",
    "something",
    "spicy",
    "suggest",
    "the",
    "vegan",
    "veg",
    "vegetarian",
    "which",
    "what",
    "with",
    "without",
    "want",
    "wants",
    "like",
    "i",
    "is",
    "are",
    "we",
    "you",
    "can",
    "could",
    "would",
    "need",
    "craving",
    "serve",
    "serves",
    "for",
    "same",
    "chicken",
    "peanut",
    "allergy-friendly",
    "authentic",
    "best",
    "comfort",
    "delicious",
    "dessert",
    "desserts",
    "dairy-free",
    "gluten-free",
    "home-style",
    "high-protein",
    "indian-style",
    "quick",
    "rice",
    "traditional",
}
_AMBIGUOUS_CATALOG_CUISINES = {"biryani", "healthy", "seafood"}
_CUISINE_REFERENCE_WORDS = {
    "all",
    "another",
    "any",
    "current",
    "different",
    "keep",
    "new",
    "other",
    "previous",
    "same",
    "that",
    "this",
}
_NON_CUISINE_MODIFIERS = {
    "aloo",
    "biryani",
    "budget",
    "budget-friendly",
    "butter",
    "cake",
    "chaat",
    "cheap",
    "cheaper",
    "cheese",
    "chole",
    "cold",
    "curries",
    "curry",
    "dal",
    "diet",
    "dosa",
    "early",
    "else",
    "extra",
    "family",
    "fast",
    "favorite",
    "favourite",
    "first",
    "fish",
    "fresh",
    "fried",
    "garlic",
    "gobi",
    "gulab",
    "halwa",
    "hot",
    "idli",
    "jamun",
    "keto",
    "khichdi",
    "kids",
    "korma",
    "kulcha",
    "lassi",
    "late",
    "less",
    "masala",
    "momos",
    "more",
    "most",
    "mushroom",
    "mutton",
    "naan",
    "nearby",
    "next",
    "nice",
    "noodles",
    "office",
    "onion",
    "only",
    "open",
    "pakora",
    "palak",
    "paneer",
    "paratha",
    "party",
    "pasta",
    "pizza",
    "prawn",
    "prawns",
    "pulao",
    "raita",
    "rajma",
    "random",
    "rasam",
    "roti",
    "salad",
    "sambar",
    "samosa",
    "sandwich",
    "seafood",
    "second",
    "shrimp",
    "similar",
    "soup",
    "special",
    "spinach",
    "street",
    "such",
    "sweet",
    "tandoori",
    "tasty",
    "third",
    "tikka",
    "tofu",
    "tomato",
    "top",
    "top-rated",
    "uttapam",
    "vada",
    "vegan",
    "warm",
    "yummy",
}
_EXPLICIT_CUISINE = re.compile(
    r"\bcuisine\s*:\s*(?P<label>[a-z-]+(?:\s+[a-z-]+){0,2}?)"
    r"(?=\s+(?:in|under|within|from|for)\b|[.!?;,]|$)"
    r"|\b(?P<modifier>(?:[a-z-]+\s+){0,2}[a-z-]+)\s+cuisine\b"
)
_FOOD_MODIFIER = re.compile(
    r"\b((?:[a-z-]+\s+){0,2}[a-z-]+)\s+(?:food|dishes|restaurants?|options?|breakfast|brunch|lunch|dinner|supper)\b"
)
_CITIES = ("Bengaluru", "Pune", "Mumbai", "Delhi", "Hyderabad", "Chennai")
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
    "change",
    "quantity",
    "set",
    "update",
    "remove",
    "delete",
    "take",
    "out",
    "hata",
    "do",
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
    normalized = " ".join(text.split()).rstrip(" .?!")
    first, _, last = normalized.partition(", ")
    if _FAREWELL.fullmatch(normalized) or (
        _THANKS.fullmatch(first) and _FAREWELL.fullmatch(last)
    ):
        return Intent(action="say_goodbye", direct=True)
    if _THANKS.fullmatch(normalized):
        return Intent(action="thank_user", direct=True)
    if normalized == "reset ordering restrictions":
        return Intent(action="reset_ordering_safety", direct=True)
    if _GREETING.fullmatch(normalized):
        return Intent(action="greet", direct=True)
    if _IDENTITY.fullmatch(normalized):
        return Intent(action="introduce_genie", direct=True)
    if _CAPABILITIES.fullmatch(normalized):
        return Intent(action="explain_capabilities", direct=True)
    if re.search(r"\bnon[ -]?(?:veg|vegetarian)\b", normalized) and re.search(
        r"\b(?:jain|vegetarian|veg)\b",
        re.sub(r"\bnon[ -]?(?:veg|vegetarian)\b", "", normalized),
    ):
        return Intent(action="clarify_diet", direct=True)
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
        r"(?:(?:place|preview|review) (?:my |the )?order|checkout|check out|order now)[.!]?",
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


def mentions(text: str, value: str) -> bool:
    phrase = r"\s+".join(map(re.escape, value.casefold().split()))
    return bool(phrase and re.search(r"(?<!\w)" + phrase + r"(?!\w)", text.casefold()))


def cuisine_request(text: str, cuisines: tuple[str, ...]) -> tuple[str | None, bool]:
    skip = _GENERIC_FOOD_WORDS | _STOP | _CUISINE_REFERENCE_WORDS
    explicit = _EXPLICIT_CUISINE.search(text)
    if explicit and explicit["label"]:
        label = explicit["label"]
        match = next((name for name in cuisines if name.casefold() == label), None)
        if match:
            return match, False
        return (label, True) if label not in skip else (None, False)
    if explicit and explicit["modifier"]:
        modifier = explicit["modifier"]
        for name in sorted(cuisines, key=len, reverse=True):
            if modifier.endswith(name.casefold()) and mentions(modifier, name):
                return name, False
        words = modifier.split()
        while words and words[0] in skip:
            words.pop(0)
        if words:
            return " ".join(words), True
    known = next(
        (
            name
            for name in sorted(cuisines, key=len, reverse=True)
            if mentions(text, name)
            and (
                name.casefold() not in _GENERIC_FOOD_WORDS | _AMBIGUOUS_CATALOG_CUISINES
                or re.search(r"\b" + re.escape(name.casefold()) + r"\s+cuisine\b", text)
            )
        ),
        None,
    )
    if known:
        return known, False
    if re.search(r"\bdesserts?\b", text) and (
        desserts := next(
            (name for name in cuisines if name.casefold() == "desserts"), None
        )
    ):
        return desserts, False
    match = _FOOD_MODIFIER.search(text)
    if match:
        words = match[1].split()
        while words and (
            words[0] in skip | _NON_CUISINE_MODIFIERS
            or words[0].endswith(("-free", "-friendly", "-style"))
        ):
            words.pop(0)
        if words and not any(
            word in skip | _NON_CUISINE_MODIFIERS
            or word.endswith(("-free", "-friendly", "-style"))
            for word in words
        ):
            candidate = " ".join(words)
            known_match = next(
                (name for name in cuisines if name.casefold() == candidate), None
            )
            return (known_match, False) if known_match else (candidate, True)
    return None, False


def update_constraints(
    memory: Memory,
    text: str,
    stored_diet: str,
    cuisines: tuple[str, ...],
    *,
    allow_diet: bool = True,
) -> bool:
    """Derive safety-narrowing constraints only from the actual human message."""
    lower = text.casefold()
    fields = memory.limits.model_dump()
    prior = (
        memory.cuisine,
        memory.cuisine_unsupported,
        memory.restaurant_name,
        memory.city,
    )
    prior_unresolved = memory.allergy_unresolved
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
    if requested and allow_diet:
        fields["diet"] = stricter_diet(
            stricter_diet(stored_diet, fields["diet"]), requested
        )

    allergens, unresolved, explicit_resolution = allergy_declaration(text)
    fields["exclude_allergens"] = sorted(set(fields["exclude_allergens"]) | allergens)
    if memory.allergy_unresolved and confirms_no_additional_allergies(text):
        memory.allergy_unresolved = False
    elif unresolved:
        memory.allergy_unresolved = True
    elif explicit_resolution and allergens:
        memory.allergy_unresolved = False

    for amount in _MONEY_LIMIT.finditer(lower):
        if amount["for"] and not (amount["currency"] or amount["unit"]):
            continue
        rupees = int(amount["amount"].replace(",", ""))
        if rupees > 0:
            key = "max_price" if amount["item"] or amount["each"] else "max_total"
            if amount["bound"] in {"under", "below", "less than"}:
                rupees -= 1
            fields[key if rupees else "max_price"] = rupees
    eta = re.search(
        r"\b(within|under|below|in|up to)\s+(\d{1,3})[ -]*(?:minutes?|mins?)\b", lower
    )
    if eta and int(eta[2]) > 0:
        bound = int(eta[2]) - (eta[1] in {"under", "below"})
        fields["max_eta_minutes"] = max(1, bound)
    if re.search(r"\b(?:very spicy|extra spicy)\b", lower):
        fields["min_spice_level"] = 4
    elif re.search(r"\bspicy\b", lower) and not re.search(
        r"\b(?:not|less|no) spicy\b", lower
    ):
        fields["min_spice_level"] = 3

    if re.search(
        r"\b(?:new (?:food )?search|start (?:a )?new (?:food )?request)\b", lower
    ):
        memory.city = memory.cuisine = memory.restaurant_name = None
        memory.cuisine_unsupported = False
        memory.choices = []
        memory.restaurant_names = {}
    elif re.search(
        r"\b(?:any|all|other|another|different)\s+cuisines?\b|"
        r"\b(?:clear|forget)\s+(?:that|the)?\s*cuisine\b",
        lower,
    ):
        memory.cuisine = None
        memory.cuisine_unsupported = False

    if wants_different_dishes(lower) or re.search(
        r"\b(?:any|other|another|different)\s+restaurants?\b|\bfrom anywhere\b",
        lower,
    ):
        memory.restaurant_name = None

    if cuisines:
        cuisine, unsupported = cuisine_request(lower, cuisines)
        if cuisine:
            if memory.cuisine and memory.cuisine != cuisine:
                memory.restaurant_name = None
            memory.cuisine = cuisine
            memory.cuisine_unsupported = unsupported
    for city in _CITIES:
        if mentions(lower, city):
            memory.city = city
            break
    restaurant = re.search(
        r"\bfrom\s+([A-Za-z][A-Za-z '&.-]*?\s\d{1,3})\b", text, re.IGNORECASE
    )
    if restaurant:
        memory.restaurant_name = restaurant[1]
    elif re.search(r"\bR\d{3}\b", text, re.IGNORECASE):
        memory.restaurant_name = None
        memory.cuisine = None
        memory.cuisine_unsupported = False
    result = SelectionLimits.model_validate(fields)
    changed = result != memory.limits or prior != (
        memory.cuisine,
        memory.cuisine_unsupported,
        memory.restaurant_name,
        memory.city,
    )
    memory.limits = result
    return changed or prior_unresolved != memory.allergy_unresolved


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
    referring = re.search(r"\b(?:it|that|this|those|these)\b", message, re.IGNORECASE)
    if (
        not matches
        and len(candidates) == 1
        and ((editing and not words) or referring)
        and not (editing and words)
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


def _dish_filter(message: str, value: Any) -> str | None:
    if not isinstance(value, str) or not mentions(message, value):
        return None
    normalized = value.casefold().strip()
    if normalized not in _MEAL_OCCASIONS:
        return value if set(normalized.split()) - _GENERIC_FOOD_WORDS else None
    if re.search(
        r"\b(?:dish|item)\s+(?:called|named)\s+['\"]?"
        + re.escape(value.casefold().strip())
        + r"\b",
        message.casefold(),
    ):
        return value
    return None


def sealed_arguments(
    name: str, arguments: dict[str, Any], memory: Memory, message: str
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
        proposed = {"constraints": limits, "limit": 5}
        if memory.limits.max_total is not None:
            limits["max_price"] = min(
                limits.get("max_price", memory.limits.max_total),
                memory.limits.max_total,
            )
        if (
            memory.choices
            and not _MONEY_LIMIT.search(message.casefold())
            and re.search(r"\b(?:cheaper|less expensive)\b", message.casefold())
        ):
            cheapest_previous = min(dish.price for dish in memory.choices)
            limits["max_price"] = min(
                limits.get("max_price", cheapest_previous),
                max(0, cheapest_previous - 1),
            )
        if dish := _dish_filter(message, arguments.get("dish")):
            proposed["dish"] = dish
        if name == "get_menu":
            proposed["restaurant_id"] = arguments.get("restaurant_id")
    if name == "search_restaurants":
        proposed["open_only"] = True
        restaurant = arguments.get("name")
        if (
            isinstance(restaurant, str)
            and restaurant.casefold().strip() not in _GENERIC_FOOD_WORDS
            and mentions(message, restaurant)
        ):
            proposed["name"] = restaurant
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


def wants_different_dishes(message: str) -> bool:
    return bool(_DIFFERENT.search(message.casefold()))
