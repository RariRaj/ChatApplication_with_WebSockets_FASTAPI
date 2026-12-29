from datetime import datetime

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)

from typing import Literal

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


    # Room creation request
class RoomCreate(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True
    )

    name: str = Field(
        min_length=3,
        max_length=100
    )

    description: str | None = Field(
        default=None,
        max_length=500
    )

    @field_validator("name")
    @classmethod
    def validate_room_name(cls, value: str) -> str:

        if not value.strip():
            raise ValueError("Room name cannot be empty")

        return value

    @field_validator("description")
    @classmethod
    def normalize_description(
        cls,
        value: str | None
    ) -> str | None:

        return value or None


# Room response
class RoomResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None
    created_by: int
    created_at: datetime


# Room membership response
class RoomMembershipResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    room_id: int
    joined_at: datetime


# Public information about a room member
class RoomMemberResponse(BaseModel):

    user_id: int
    username: str
    joined_at: datetime


# Paginated room list
class RoomListResponse(BaseModel):

    total: int
    page: int
    page_size: int
    rooms: list[RoomResponse]


# General success message
class SuccessResponse(BaseModel):

    message: str

# ==========================================================
# WebSocket Message Schemas
# ==========================================================


class WebSocketAuthMessage(BaseModel):
    """Validate the first authentication message."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    type: Literal["auth"]

    token: SecretStr = Field(
        min_length=1,
        max_length=8000
    )


class IncomingChatMessage(BaseModel):
    """Validate incoming chat messages."""

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    type: Literal["message"]

    content: str = Field(
        min_length=1,
        max_length=2000
    )

    @field_validator("content", mode="before")
    @classmethod
    def clean_content(cls, value):

        if not isinstance(value, str):
            return value

        value = value.strip()

        if not value:
            raise ValueError(
                "Message cannot be empty."
            )

        if "\x00" in value:
            raise ValueError(
                "Message contains an invalid null character."
            )

        return value


class OutgoingChatMessage(BaseModel):
    """Represent a chat message sent by the server."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["message"] = "message"

    room_id: int = Field(gt=0)

    user_id: int = Field(gt=0)

    username: str = Field(min_length=1)

    content: str = Field(
        min_length=1,
        max_length=2000
    )


class WebSocketSystemMessage(BaseModel):
    """Represent system notifications."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["system"] = "system"

    room_id: int = Field(gt=0)

    message: str = Field(min_length=1)


class WebSocketErrorMessage(BaseModel):
    """Represent a WebSocket error response."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["error"] = "error"

    code: str

    message: str


class WebSocketAuthSuccess(BaseModel):
    """Represent a successful WebSocket authentication."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["auth_success"] = "auth_success"

    room_id: int = Field(gt=0)

    user_id: int = Field(gt=0)

    username: str

    message: str

# ==========================================================
# Persistent Message Schemas
# ==========================================================


class SavedChatMessage(OutgoingChatMessage):
    """Represent a message successfully stored in the database."""

    id: int = Field(gt=0)

    created_at: datetime


class MessageHistoryResponse(BaseModel):
    """Represent a paginated collection of saved messages."""

    room_id: int = Field(gt=0)

    messages: list[SavedChatMessage]

    has_more: bool

    next_before_id: int | None = None