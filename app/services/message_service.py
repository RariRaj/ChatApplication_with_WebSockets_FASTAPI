from pydantic import ValidationError

from app.schemas import (
    IncomingChatMessage,
    WebSocketErrorMessage,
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