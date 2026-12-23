from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.schemas.user import Allergens, Budget, City, Diet, UserProfileInput

NormalizedEmail = Annotated[EmailStr, AfterValidator(str.lower)]


class SignupRequest(UserProfileInput):
    email: NormalizedEmail
    password: SecretStr = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    password: SecretStr = Field(min_length=1, max_length=128)


class AccessTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class EvaluationTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    diet: Diet
    allergens: Allergens
    city: City
    budget: Budget


class EvaluationTokenResponse(BaseModel):
    token: str
