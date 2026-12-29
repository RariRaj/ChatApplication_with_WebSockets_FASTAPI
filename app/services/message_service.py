from pydantic import ValidationError

from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas import (
    IncomingChatMessage,
    WebSocketErrorMessage,
    SavedChatMessage,
    MessageHistoryResponse,
)
from app.database import AsyncSessionLocal

from app.models import (
    Message,
    RoomMember,
    User,
)

class MessageValidationError(Exception):
    """Represent a recoverable chat message validation error."""

    def __init__(self, code: str, message: str):

        self.code = code

        self.message = message

        super().__init__(message)


def validate_chat_message(
    raw_text: str
) -> IncomingChatMessage:
    """Parse and validate a WebSocket chat message."""

    try:

        return IncomingChatMessage.model_validate_json(
            raw_text
        )

    except ValidationError as exc:

        errors = exc.errors(
            include_input=False,
            include_url=False,
            include_context=False
        )

        error_types = {
            error["type"]
            for error in errors
        }

        if "json_invalid" in error_types:

            raise MessageValidationError(
                "INVALID_JSON",
                "Message must contain valid JSON."
            ) from None

        if "extra_forbidden" in error_types:

            raise MessageValidationError(
                "EXTRA_FIELDS",
                "Unexpected message fields are not allowed."
            ) from None

        if "literal_error" in error_types:

            raise MessageValidationError(
                "UNSUPPORTED_EVENT",
                "Unsupported message type."
            ) from None

        if "missing" in error_types:

            raise MessageValidationError(
                "MISSING_FIELD",
                "Both type and content are required."
            ) from None

        if "string_too_long" in error_types:

            raise MessageValidationError(
                "MESSAGE_TOO_LONG",
                "Message cannot exceed 2000 characters."
            ) from None

        if "string_type" in error_types:

            raise MessageValidationError(
                "INVALID_CONTENT_TYPE",
                "Message content must be a string."
            ) from None

        if "value_error" in error_types:

            raise MessageValidationError(
                "INVALID_CONTENT",
                "Message cannot be blank or contain null characters."
            ) from None

        raise MessageValidationError(
            "INVALID_MESSAGE",
            "Invalid chat message format."
        ) from None


def build_error_response(
    error: MessageValidationError
) -> dict:
    """Build a standard WebSocket validation error response."""

    return WebSocketErrorMessage(
        code=error.code,
        message=error.message
    ).model_dump(mode="json")

# ==========================================================
# Database Message Operations
# ==========================================================


class MessageAccessError(Exception):
    """Raised when the user cannot send messages to the room."""

    pass


def as_utc(value: datetime) -> datetime:
    """Represent SQLite UTC timestamps as timezone-aware values."""

    if value.tzinfo is None:

        return value.replace(
            tzinfo=timezone.utc
        )

    return value.astimezone(timezone.utc)


async def save_chat_message(
    room_id: int,
    user_id: int,
    content: str
) -> SavedChatMessage:
    """Save an authorised message and return its database details."""

    async with AsyncSessionLocal() as db:

        try:

            # SQLite-specific transaction for checking and writing
            await db.execute(
                text("BEGIN IMMEDIATE")
            )

            # Verify active account and room membership
            statement = (
                select(User.username)
                .join(
                    RoomMember,
                    RoomMember.user_id == User.id
                )
                .where(
                    User.id == user_id,
                    User.is_active.is_(True),
                    RoomMember.room_id == room_id
                )
            )

            username = await db.scalar(statement)

            if username is None:

                raise MessageAccessError(
                    "User no longer has access to this room."
                )

            # Create the database message
            new_message = Message(
                user_id=user_id,
                room_id=room_id,
                content=content
            )

            db.add(new_message)

            # Generate database values without committing yet
            await db.flush()

            await db.refresh(new_message)

            # Construct the response before releasing the session
            saved_message = SavedChatMessage(
                id=new_message.id,
                room_id=new_message.room_id,
                user_id=new_message.user_id,
                username=username,
                content=new_message.content,
                created_at=as_utc(
                    new_message.created_at
                )
            )

            # Permanently save the message
            await db.commit()

            return saved_message

        except Exception:

            await db.rollback()

            raise

async def get_message_history(
    db: AsyncSession,
    room_id: int,
    before_id: int | None = None,
    limit: int = 20
) -> MessageHistoryResponse:
    """Retrieve a page of messages using cursor pagination."""

    statement = (
        select(
            Message.id,
            Message.room_id,
            Message.user_id,
            User.username,
            Message.content,
            Message.created_at
        )
        .select_from(Message)
        .join(
            User,
            User.id == Message.user_id
        )
        .where(
            Message.room_id == room_id
        )
    )

    # Retrieve messages older than the cursor
    if before_id is not None:

        statement = statement.where(
            Message.id < before_id
        )

    # Retrieve one additional record to check for older messages
    statement = (
        statement
        .order_by(Message.id.desc())
        .limit(limit + 1)
    )

    result = await db.execute(statement)

    rows = result.mappings().all()

    # Determine whether additional history exists
    has_more = len(rows) > limit

    # Remove the extra record
    rows = rows[:limit]

    # Convert newest-first results into chronological order
    rows.reverse()

    messages = [

        SavedChatMessage(
            id=row["id"],
            room_id=row["room_id"],
            user_id=row["user_id"],
            username=row["username"],
            content=row["content"],
            created_at=as_utc(
                row["created_at"]
            )
        )

        for row in rows
    ]

    # Oldest returned message becomes the next cursor
    next_before_id = (
        messages[0].id
        if has_more and messages
        else None
    )

    return MessageHistoryResponse(
        room_id=room_id,
        messages=messages,
        has_more=has_more,
        next_before_id=next_before_id
    )