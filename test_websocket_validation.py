import json
import unittest

from pydantic import ValidationError

from app.schemas import (
    OutgoingChatMessage,
    WebSocketAuthMessage,
)

from app.services.message_service import (
    MessageValidationError,
    build_error_response,
    validate_chat_message,
)


class TestWebSocketValidation(unittest.TestCase):

    def test_valid_message(self):

        raw_text = json.dumps({
            "type": "message",
            "content": "Hello Rari"
        })

        message = validate_chat_message(raw_text)

        self.assertEqual(message.type, "message")

        self.assertEqual(
            message.content,
            "Hello Rari"
        )

    def test_whitespace_removed(self):

        raw_text = json.dumps({
            "type": "message",
            "content": "  Hello  "
        })

        message = validate_chat_message(raw_text)

        self.assertEqual(message.content, "Hello")

    def test_unicode_message(self):

        content = "Hello 😊 നമസ്കാരം नमस्ते"

        raw_text = json.dumps({
            "type": "message",
            "content": content
        })

        message = validate_chat_message(raw_text)

        self.assertEqual(message.content, content)

    def test_exactly_2000_characters(self):

        raw_text = json.dumps({
            "type": "message",
            "content": "A" * 2000
        })

        message = validate_chat_message(raw_text)

        self.assertEqual(
            len(message.content),
            2000
        )

    def test_invalid_messages(self):

        test_cases = [

            (
                "Empty content",
                {
                    "type": "message",
                    "content": ""
                },
                "INVALID_CONTENT"
            ),

            (
                "Whitespace-only content",
                {
                    "type": "message",
                    "content": "    "
                },
                "INVALID_CONTENT"
            ),

            (
                "Tabs and newlines",
                {
                    "type": "message",
                    "content": "\t\n"
                },
                "INVALID_CONTENT"
            ),

            (
                "Missing content",
                {
                    "type": "message"
                },
                "MISSING_FIELD"
            ),

            (
                "Missing type",
                {
                    "content": "Hello"
                },
                "MISSING_FIELD"
            ),

            (
                "Unsupported event",
                {
                    "type": "typing",
                    "content": "Hello"
                },
                "UNSUPPORTED_EVENT"
            ),

            (
                "Numeric content",
                {
                    "type": "message",
                    "content": 123
                },
                "INVALID_CONTENT_TYPE"
            ),

            (
                "Boolean content",
                {
                    "type": "message",
                    "content": True
                },
                "INVALID_CONTENT_TYPE"
            ),

            (
                "Null content",
                {
                    "type": "message",
                    "content": None
                },
                "INVALID_CONTENT_TYPE"
            ),

            (
                "Message too long",
                {
                    "type": "message",
                    "content": "A" * 2001
                },
                "MESSAGE_TOO_LONG"
            ),

            (
                "Unexpected username",
                {
                    "type": "message",
                    "content": "Hello",
                    "username": "admin"
                },
                "EXTRA_FIELDS"
            ),

            (
                "Unexpected user ID",
                {
                    "type": "message",
                    "content": "Hello",
                    "user_id": 999
                },
                "EXTRA_FIELDS"
            ),

            (
                "Unexpected room ID",
                {
                    "type": "message",
                    "content": "Hello",
                    "room_id": 999
                },
                "EXTRA_FIELDS"
            ),

            (
                "Null character",
                {
                    "type": "message",
                    "content": "Hello\x00World"
                },
                "INVALID_CONTENT"
            ),
        ]

        for name, payload, expected_code in test_cases:

            with self.subTest(name=name):

                with self.assertRaises(
                    MessageValidationError
                ) as context:

                    validate_chat_message(
                        json.dumps(payload)
                    )

                self.assertEqual(
                    context.exception.code,
                    expected_code
                )

    def test_invalid_json(self):

        with self.assertRaises(
            MessageValidationError
        ) as context:

            validate_chat_message(
                "{invalid json}"
            )

        self.assertEqual(
            context.exception.code,
            "INVALID_JSON"
        )

    def test_error_response(self):

        error = MessageValidationError(
            "INVALID_JSON",
            "Invalid JSON message."
        )

        response = build_error_response(error)

        self.assertEqual(
            response,
            {
                "type": "error",
                "code": "INVALID_JSON",
                "message": "Invalid JSON message."
            }
        )

    def test_outgoing_message(self):

        message = OutgoingChatMessage(
            room_id=1,
            user_id=2,
            username="rahul",
            content="Hello"
        )

        response = message.model_dump(mode="json")

        self.assertEqual(
            response["type"],
            "message"
        )

        self.assertEqual(
            response["username"],
            "rahul"
        )

    def test_valid_authentication_message(self):

        message = WebSocketAuthMessage.model_validate({
            "type": "auth",
            "token": "dummy-test-token"
        })

        self.assertEqual(
            message.type,
            "auth"
        )

    def test_invalid_authentication_message(self):

        with self.assertRaises(ValidationError):

            WebSocketAuthMessage.model_validate({
                "type": "auth",
                "token": "dummy-test-token",
                "user_id": 100
            })


if __name__ == "__main__":

    unittest.main()