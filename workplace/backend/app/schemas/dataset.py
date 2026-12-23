from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

RestaurantId = Annotated[str, StringConstraints(pattern=r"^R[0-9]{3}$")]
DishId = Annotated[str, StringConstraints(pattern=r"^D[0-9]{4}$")]
NonBlank = Annotated[str, StringConstraints(pattern=r"\S")]
OpeningHours = Annotated[
    str,
    StringConstraints(
        pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
    ),
]


class RestaurantRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    id: RestaurantId
    name: NonBlank
    city: NonBlank
    cuisine: NonBlank
    description: str
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: float = Field(ge=0, le=5)
    open_hours: OpeningHours
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class DishRecord(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    id: DishId
    restaurant_id: RestaurantId
    name: NonBlank
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[NonBlank]
    price: int = Field(ge=0, le=2_147_483_647)
    prep_minutes: int = Field(gt=0, le=2_147_483_647)
    rating: float = Field(ge=0, le=5)

    @model_validator(mode="after")
    def validate_jain_classification(self) -> Self:
        if self.jain_friendly and self.veg_type != "veg":
            raise ValueError("Jain-friendly dishes must be vegetarian")
        return self
