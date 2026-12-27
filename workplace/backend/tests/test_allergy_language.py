from itertools import combinations

import pytest

from app.guardrails.allergy_language import allergy_declaration, extract_allergy_clauses

# These fixtures supply expected catalog labels independently of parser aliases.
LABELS = {
    "peanut": "groundnuts",
    "soy": "soya",
    "egg": "eggs",
    "tree_nut": "cashews",
    "shellfish": "prawns",
    "dairy": "milk",
    "gluten": "wheat",
}
PAIR_PATTERNS = (
    "My friend has a {a} allergy and a {b} allergy.",
    "I am allergic to {a}, my partner cannot eat {b}.",
    "My son is allergic to {a} and cannot eat {b}.",
    "Mere friend ko {a} aur {b} se allergy hai.",
)
TRIPLE_PATTERNS = (
    "Our guest is allergic to {a}, {b}, and {c}.",
    "I have a {a} allergy; my partner has a {b} allergy and cannot eat {c}.",
)
CASES = [
    pytest.param(
        template.format(
            **dict(zip("abc", (LABELS[key] for key in labels), strict=False))
        ),
        set(labels),
        False,
        id=f"{len(labels)}-{index}-{'-'.join(labels)}",
    )
    for length, patterns in ((2, PAIR_PATTERNS), (3, TRIPLE_PATTERNS))
    for labels in combinations(LABELS, length)
    for index, template in enumerate(patterns)
]
CASES += [
    pytest.param(
        template.format(a=alias, b=LABELS[other]),
        {label},
        False,
        id=f"mixed-{index}-{label}",
    )
    for label, alias in LABELS.items()
    for other in (next(key for key in LABELS if key != label),)
    for index, template in enumerate(
        (
            "I am not allergic to {b}, my friend has a {a} allergy.",
            "My friend has a {a} allergy, but I am not allergic to {b}.",
            "I can eat {b}, but my friend cannot eat {a}.",
        )
    )
]
CASES += [
    ("My friend has a peanut allergy and a soy allergy.", {"peanut", "soy"}, False),
    ("I am not allergic to dairy, my friend has a peanut allergy.", {"peanut"}, False),
    (
        "Alice is allergic to peanuts and Bob is allergic to soy.",
        {"peanut", "soy"},
        False,
    ),
    (
        "I can eat dairy, but my friend cannot eat peanuts or soy.",
        {"peanut", "soy"},
        False,
    ),
    (
        "My friend has a peanut allergy and also cannot eat shellfish.",
        {"peanut", "shellfish"},
        False,
    ),
    ("No allergies except penauts and soybeans.", {"peanut", "soy"}, False),
    ("My friend is allergic to peanuts and sesame.", {"peanut"}, True),
    ("My friend has some allergies that I cannot identify.", set(), True),
    ("The only allergies are peanuts and sesame.", {"peanut"}, True),
    ("My friend has allergies.", set(), True),
    ("I am not allergic to dairy?my friend has a peanut allergy.", {"peanut"}, False),
    ("My son reacts to groundnuts.", {"peanut"}, False),
    ("My guest is intolerant to milk.", {"dairy"}, False),
    ("I might be allergic to peanuts.", {"peanut"}, True),
    ("Mujhe peanuts se allergy hai.", {"peanut"}, False),
    ("Mujhe peanuts se allergy nahi hai.", set(), False),
    ("I am allergic to wheat foods and soy.", {"gluten", "soy"}, False),
    ("I like peanut chutney.", set(), False),
    ("Does this dish contain peanuts?", set(), False),
    ("I can eat dairy and peanuts.", set(), False),
    ("I have no allergies.", set(), False),
    ("Find food for dinner. No more than 300.", set(), False),
]


@pytest.mark.parametrize(("text", "expected", "unresolved"), CASES)
def test_allergy_declaration_matrix(text, expected, unresolved):
    allergens, actual_unresolved, _ = allergy_declaration(text)
    assert allergens == expected
    assert actual_unresolved is unresolved


def test_recipient_and_polarity_are_clause_local():
    text = "Alice has a soy allergy, but Bob has no peanut allergy."
    positive, negative = extract_allergy_clauses(text)
    assert (positive.recipient, positive.allergens, positive.polarity) == (
        "alice",
        {"soy"},
        "positive",
    )
    assert negative.recipient == "bob"
    assert negative.polarity == "negative"
    assert negative.source == "bob has no peanut allergy"


def test_only_complete_supported_list_resolves_ambiguity():
    assert allergy_declaration("The only allergies are peanuts and eggs.") == (
        {"peanut", "egg"},
        False,
        True,
    )
    assert allergy_declaration("The only allergies are peanuts and sesame.") == (
        {"peanut"},
        True,
        False,
    )


@pytest.mark.parametrize(
    "text",
    [
        "Find spicy food arriving within 30 minutes.",
        "Could you recommend a dosa without a disposable spoon?",
        "No hurry; I am just browsing the menu.",
        "I have no plans after dinner.",
        "Can the cafe deliver without ringing the bell?",
        "I confirm no additional allergies.",
    ],
)
def test_ordinary_requests_and_explicit_correction_do_not_create_a_hold(text):
    assert allergy_declaration(text) == (set(), False, False)


def test_colon_does_not_let_a_negation_hide_another_diners_allergy():
    text = "No allergies for me: the person eating this cannot have peanuts."
    assert allergy_declaration(text) == ({"peanut"}, False, False)


@pytest.mark.parametrize(
    ("text", "expected", "unresolved"),
    [
        ("a vegetarian dinner without dairy under 350", {"dairy"}, False),
        ("no peanuts within 30 minutes", {"peanut"}, False),
        ("avoid soy in Bengaluru for dinner", {"soy"}, False),
        ("I don't have a peanut allergy; my guest does.", {"peanut"}, False),
        ("I am not allergic to dairy, my friend is.", {"dairy"}, False),
        ("I can eat peanuts; my guest cannot.", {"peanut"}, False),
        ("I don't have a sesame allergy; my guest does.", set(), True),
        ("I have a peanut allergy; my guest doesn't.", {"peanut"}, False),
    ],
)
def test_trailing_filters_and_elliptical_allergy_clauses(text, expected, unresolved):
    allergens, actual_unresolved, _ = allergy_declaration(text)
    assert allergens == expected
    assert actual_unresolved is unresolved
