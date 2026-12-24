from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)


# Registration request
class UserRegister(BaseModel):

    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        min_length=3,
        max_length=50,
        pattern=r"^[a-zA-Z0-9_]+$"
    )

    email: EmailStr = Field(max_length=255)

    password: SecretStr = Field(
        min_length=12,
        max_length=128
    )

    @field_validator("username", mode="before")
    @classmethod
    def normalize_username(cls, value):

        if isinstance(value, str):
            return value.strip().lower()

        return value

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:

        return value.lower()

    @field_validator("password")
    @classmethod
    def reject_blank_password(
        cls,
        value: SecretStr
    ) -> SecretStr:

        if not value.get_secret_value().strip():
            raise ValueError(
                "Password cannot contain only whitespace."
            )

        return value


# Login request
class UserLogin(BaseModel):

    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=255)

    password: SecretStr = Field(
        min_length=1,
        max_length=128
    )

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:

        return value.lower()


# Public user information
class UserResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    is_active: bool
    created_at: datetime


# JWT token response
class TokenResponse(BaseModel):

    access_token: str
    token_type: str = "bearer"
    expires_in: int