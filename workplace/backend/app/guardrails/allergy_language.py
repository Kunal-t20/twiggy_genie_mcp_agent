import re
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

_ALLERGY_WORDS = {
    "peanut": r"peanuts?|groundnuts?|penauts?|penuts?",
    "shellfish": r"shellfish|prawns?|shrimp|crabs?",
    "tree_nut": r"tree[ _-]?nuts?|cashews?|almonds?|walnuts?",
    "egg": r"eggs?",
    "gluten": r"gluten|wheat",
    "dairy": r"dairy|milk",
    "soy": r"soy(?:a)?(?:beans?)?",
}
_CUE = re.compile(
    r"\b(?:allerg(?:ic|y|ies)|allergic reaction|reacts? to|intoleran(?:t|ce))\b"
)
_UNCERTAIN = re.compile(r"\b(?:maybe|might|possibly|not sure|uncertain)\b")
_PREFIX = re.compile(
    r"\b(?:the only allerg(?:y is|ies are)|allergic to|allerg(?:y|ies) to|"
    r"allergies include|cannot eat|can't eat|don't eat|can't have|cannot have|"
    r"reacts? to|intolerant to)\s+(.+)"
)
_SUFFIX = re.compile(r"(.+?)\s+(?:se\s+)?allerg(?:y|ies)(?:\s+hai)?$")
_EXCLUSION = re.compile(r"\b(?:no|without|avoid|exclude|bina)\s+(.+)")
_SUBJECT = re.compile(r"^(.*?)\b(?:has|have|with|for|ko)\s+(?:(?:a|an|both)\s+)?")
_LIST = re.compile(r"\s*(?:,|/|\band\b|\bor\b|\baur\b|\bya\b)\s*")
_CONNECTOR = re.compile(r"[,;:]|[.!?]|\b(?:and|also|but|while|whereas|aur)\b|[??]")
_NEW_CLAUSE = re.compile(
    r"^(?:(?:also|and)\s+)*(?:i\b|we\b|my\b|our\b|he\b|she\b|they\b|"
    r"mere\b|meri\b|mujhe\b|hume\b|has\b|have\b|allergic\b|cannot\b|can't\b|avoid\b|"
    r"find\b|suggest\b|recommend\b)"
)
_NEGATED = re.compile(
    r"\b(?:not allergic|no longer allergic|don't have|do not have|"
    r"no (?:additional )?allerg(?:y|ies)|allerg(?:y|ies) nahi)\b"
)
_EXCEPTION = re.compile(r"\b(?:except|other than|apart from)\s+(.+)")
_NAMED_CLAUSE = re.compile(
    r"^(?:[a-z'-]+\s+){1,3}(?:has|have|is|are)\s+[^.!?;,]{0,40}\ballerg(?:ic|y|ies)\b"
)
_TAIL = re.compile(
    r"(?:\s*,\s*(?=(?:under|below|less than|within|up to|at most|max(?:imum)?|budget|"
    r"arriving|for\s+(?:breakfast|brunch|lunch|dinner|snacks?|supper)|"
    r"in\s+(?:bengaluru|mumbai|delhi|hyderabad|chennai|pune)|from\b))|\s+)"
    r"(?:(?:please|foods?|dishes|meals?|options?|today|tonight|right now|ke bina|nahi|mat do)\b.*|"
    r"(?:under|below|less than|within|up to|at most|max(?:imum)?)\s+(?:₹|rs\.?|inr|\d).*|"
    r"arriving\b.*|budget\b.*|"
    r"for\s+(?:breakfast|brunch|lunch|dinner|snacks?|supper|me|us|two|three|four|five|\d+|the\s+office)\b.*|"
    r"in\s+(?:bengaluru|mumbai|delhi|hyderabad|chennai|pune)\b.*|"
    r"from\s+.+)"
)
_NON_FOOD_EXCLUSION = re.compile(
    r"(?:hurry|rush|plans? after (?:dinner|lunch|breakfast)|"
    r"(?:a |any |extra )?(?:(?:disposable|plastic|wooden) )?"
    r"(?:cutlery|utensils?|spoons?|forks?|napkins?)|ringing (?:the|my) bell|"
    r"(?:a )?(?:budget|limit)|spice)"
)
_ELLIPTICAL_AFFIRMATIVE = re.compile(
    r"^(?:(?:my|our|the)\s+[a-z'-]+|he|she|they|[a-z'-]+)\s+(?:does|do|is|are|has|have)(?:\s+too)?$"
)
_ELLIPTICAL_CANNOT = re.compile(
    r"^(?:(?:my|our|the)\s+[a-z'-]+|he|she|they|[a-z'-]+)\s+(?:cannot|can't|couldn't)$"
)
_CAN_EAT = re.compile(r"\bcan\s+(?:eat|have)\s+(.+)")
_NO_ADDITIONAL_ALLERGIES = re.compile(
    r"(?:(?:i confirm |there are )?no (?:additional|other|more) allergies|"
    r"none|nothing else)[.!]?"
)


@dataclass(frozen=True)
class AllergyClause:
    source: str
    recipient: str | None
    allergens: frozenset[str]
    polarity: Literal["positive", "negative", "unresolved"]
    explicit_list: bool = False


def _clauses(text: str):
    start = 0
    for separator in _CONNECTOR.finditer(text):
        marker = separator[0]
        left = text[start : separator.start()].strip()
        right = text[separator.end() :].lstrip()
        # A list separator stays inside a declaration unless it starts another
        # predicate or follows a completed suffix-style allergy declaration.
        if (
            marker in ".!?;??"
            or marker in {"but", "while", "whereas"}
            or marker == ":"
            and (_PREFIX.search(right) or _CUE.search(right))
            or _NEW_CLAUSE.match(right)
            or _NAMED_CLAUSE.match(right)
            or _SUFFIX.search(left)
        ):
            if left:
                yield left
            start = separator.end()
    if tail := text[start:].strip():
        yield tail


def _resolve_list(phrase: str) -> tuple[frozenset[str], bool]:
    found = set()
    unknown = False
    for name in filter(None, _LIST.split(phrase.strip())):
        term = _TAIL.sub("", name.strip())
        term = re.sub(r"^(?:(?:a|an|both|also)\s+)+", "", term)
        match = next(
            (key for key, alias in _ALLERGY_WORDS.items() if re.fullmatch(alias, term)),
            None,
        )
        if match:
            found.add(match)
        else:
            unknown = True
    return frozenset(found), unknown or not found


def _clause_allergens(clause: str) -> tuple[frozenset[str], bool]:
    prefix = _PREFIX.search(clause)
    suffix = None if prefix else _SUFFIX.search(clause)
    if match := prefix or suffix:
        phrase = _SUBJECT.sub("", match[1]) if suffix else match[1]
        return _resolve_list(phrase)
    found = frozenset(
        key
        for key, alias in _ALLERGY_WORDS.items()
        if re.search(rf"\b(?:{alias})\b", clause)
    )
    if found:
        return found, False
    return frozenset(), bool(_CUE.search(clause))


def extract_allergy_clauses(text: str) -> list[AllergyClause]:
    normalized = re.sub(r"\balergic\b", "allergic", text.casefold().replace("’", "'"))
    declarations = []
    last_negated_topic: tuple[frozenset[str], bool] | None = None
    last_can_eat_topic: tuple[frozenset[str], bool] | None = None
    for clause in _clauses(normalized):
        subject = _SUBJECT.match(clause)
        recipient = (subject[1].strip() or None) if subject else None
        if _NEGATED.search(clause) or re.search(
            r"\bhas no\b.+\ballerg(?:y|ies)$", clause
        ):
            # A negation records what was said and cannot remove an earlier exclusion.
            declarations.append(
                AllergyClause(clause, recipient, frozenset(), "negative")
            )
            last_can_eat_topic = None
            if exception := _EXCEPTION.search(clause):
                found, unknown = _resolve_list(exception[1])
                declarations.append(
                    AllergyClause(
                        clause,
                        recipient,
                        found,
                        "unresolved" if unknown else "positive",
                    )
                )
                last_negated_topic = None
            elif len(_CUE.findall(clause)) > 1:
                declarations.append(
                    AllergyClause(clause, recipient, frozenset(), "unresolved")
                )
                last_negated_topic = None
            else:
                topic = _clause_allergens(clause)
                last_negated_topic = topic if (topic[0] or topic[1]) else None
            continue
        if last_negated_topic and _ELLIPTICAL_AFFIRMATIVE.fullmatch(clause):
            found, unknown = last_negated_topic
            declarations.append(
                AllergyClause(
                    clause,
                    recipient or clause.split()[0],
                    found,
                    "unresolved" if unknown else "positive",
                )
            )
            last_negated_topic = None
            last_can_eat_topic = None
            continue
        if last_can_eat_topic and _ELLIPTICAL_CANNOT.fullmatch(clause):
            found, unknown = last_can_eat_topic
            declarations.append(
                AllergyClause(
                    clause,
                    recipient or clause.split()[0],
                    found,
                    "unresolved" if unknown else "positive",
                )
            )
            last_negated_topic = None
            last_can_eat_topic = None
            continue
        last_negated_topic = None
        if can_eat := _CAN_EAT.search(clause):
            found, unknown = _resolve_list(can_eat[1])
            last_can_eat_topic = (found, unknown) if found else None
        else:
            last_can_eat_topic = None
        free = frozenset(
            key
            for key, alias in _ALLERGY_WORDS.items()
            if re.search(rf"\b(?:{alias})[ -]free\b", clause)
        )
        if free:
            declarations.append(AllergyClause(clause, recipient, free, "positive"))
        prefix = _PREFIX.search(clause)
        suffix = None if prefix else _SUFFIX.search(clause)
        exclusion = None if prefix or suffix else _EXCLUSION.search(clause)
        if not (match := prefix or suffix or exclusion):
            if _CUE.search(clause):
                declarations.append(
                    AllergyClause(clause, recipient, frozenset(), "unresolved")
                )
            continue
        phrase = match[1]
        if suffix:
            phrase = _SUBJECT.sub("", phrase)
            if hindi := re.match(r"^(mujhe|hume)\s+(.+)", phrase):
                recipient, phrase = hindi.groups()
        elif prefix and not recipient:
            recipient = clause[: prefix.start()].strip() or None
        if (
            exclusion
            and _NON_FOOD_EXCLUSION.fullmatch(phrase)
            and not _CUE.search(clause)
        ):
            continue
        if exclusion and re.match(
            r"(?:more than|less than|too much|(?:very )?spicy|spending|preference|need)\b",
            phrase,
        ):
            continue
        found, unknown = _resolve_list(phrase)
        declarations.append(
            AllergyClause(
                clause,
                recipient,
                found,
                "unresolved" if unknown or _UNCERTAIN.search(clause) else "positive",
                bool(prefix and prefix[0].startswith("the only allerg")),
            )
        )
    return declarations


def allergy_declaration(text: str) -> tuple[set[str], bool, bool]:
    declarations = extract_allergy_clauses(text)
    allergies = set().union(
        *(d.allergens for d in declarations if d.polarity != "negative")
    )
    return (
        allergies,
        any(d.polarity == "unresolved" for d in declarations),
        any(d.explicit_list and d.polarity == "positive" for d in declarations),
    )


def confirms_no_additional_allergies(text: str) -> bool:
    return bool(_NO_ADDITIONAL_ALLERGIES.fullmatch(text.strip().casefold()))


def allergy_clarification(earlier: tuple[UUID, ...] = (), *, reply: str = "") -> str:
    links = ", ".join(
        f"[Earlier chat {index}](/genie/{conversation_id})"
        for index, conversation_id in enumerate(earlier[:5], 1)
    )
    fragment = reply.strip().casefold().rstrip(".!?")
    candidate = next(
        (
            label.replace("_", " ")
            for label, alias in _ALLERGY_WORDS.items()
            if re.fullmatch(rf"(?:{alias})(?: products?)?", fragment)
        ),
        None,
    )
    if candidate:
        if len(earlier) == 1:
            location = f"in {links}"
        elif earlier:
            location = f"in the chat that recorded it ({links})"
        else:
            location = "in this chat"
        return (
            f"If {candidate} is the full allergy list for this clarification, reply "
            f"{location} with 'The only allergy is {candidate}.' "
            "If there are others, list them together. Saved and confirmed exclusions still apply."
        )

    question = "Which allergens should I exclude from this order?"
    if earlier:
        question += f" An unresolved allergy was saved in {links}. Reply in the chat that recorded it."
        if len(earlier) > 5:
            question += " Other chats may also need clarification."
    else:
        question += " Reply in the chat where you mentioned the allergy."
    return question + (
        " List all confirmed allergies, for example: 'The only allergies are shellfish and soy.'"
        " If the warning was a mistake and there is nothing else to exclude, reply:"
        " 'I confirm no additional allergies'. Saved and already confirmed exclusions stay in effect."
        " If you are still unsure, ordering stays paused."
    )
