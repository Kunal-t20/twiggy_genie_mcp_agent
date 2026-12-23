from typing import Annotated, Literal, TypedDict
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    with_config,
)

Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
City = Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]
Address = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]
Budget = Annotated[int, Field(strict=True, gt=0, le=2_147_483_647)]
Latitude = Annotated[float, Field(strict=True, ge=-90, le=90)]
Longitude = Annotated[float, Field(strict=True, ge=-180, le=180)]


def normalize_allergen(value: object) -> object:
    if isinstance(value, str):
        return "_".join(value.lower().replace("-", " ").replace("_", " ").split())
    return value


AllergenValue = Literal[
    "dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"
]
Allergen = Annotated[
    AllergenValue,
    BeforeValidator(normalize_allergen),
]
Allergens = Annotated[
    list[Allergen], AfterValidator(lambda values: list(dict.fromkeys(values)))
]


class UserProfileInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Name
    city: City
    delivery_address: Address
    diet: Diet
    allergens: Allergens = Field(default_factory=list)
    default_budget: Budget
    latitude: Latitude | None = None
    longitude: Longitude | None = None


@with_config(ConfigDict(extra="forbid"))
class UserProfileUpdate(TypedDict, total=False):
    name: Name
    city: City
    delivery_address: Address
    diet: Diet
    allergens: Allergens
    default_budget: Budget
    latitude: Latitude | None
    longitude: Longitude | None


class UserProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str
    city: str
    delivery_address: str
    diet: Diet = Field(validation_alias="dietary_preference")
    allergens: list[str]
    default_budget: int
    latitude: float | None
    longitude: float | None
