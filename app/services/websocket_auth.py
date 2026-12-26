import asyncio
import json
import time

from dataclasses import dataclass

from fastapi import WebSocket
from jwt.exceptions import InvalidTokenError

from app.database import AsyncSessionLocal
from app.models import User
from app.security import decode_access_token_claims

from app.services.room_service import (
    get_membership,
    get_room_by_id,
)


# Maximum waiting time for authentication
AUTH_TIMEOUT_SECONDS = 5


@dataclass(frozen=True)
class ConnectedUser:
    """Store authenticated WebSocket user information."""

    user_id: int
    username: str
    expires_at: float


class WebSocketAuthError(Exception):
    """Represent a WebSocket authentication failure."""

    def __init__(self, code: int, reason: str):

        self.code = code
        self.reason = reason

        super().__init__(reason)


async def authenticate_websocket(
    websocket: WebSocket,
    room_id: int
) -> ConnectedUser:
    """Authenticate a WebSocket client and verify room access."""

    # Step 1: Receive the authentication message
    try:

        raw_message = await asyncio.wait_for(
            websocket.receive(),
            timeout=AUTH_TIMEOUT_SECONDS
        )

    except asyncio.TimeoutError:

        raise WebSocketAuthError(
            4408,
            "Authentication timeout"
        ) from None

    if raw_message["type"] == "websocket.disconnect":

        from fastapi import WebSocketDisconnect

        raise WebSocketDisconnect(
            code=raw_message.get("code", 1000)
        )

    raw_text = raw_message.get("text")

    if not isinstance(raw_text, str) or len(raw_text) > 8192:

        raise WebSocketAuthError(
            4400,
            "Invalid authentication message"
        )

    # Step 2: Parse the JSON message
    try:

        data = json.loads(raw_text)

    except (json.JSONDecodeError, RecursionError):

        raise WebSocketAuthError(
            4400,
            "Invalid authentication message"
        ) from None

    if not isinstance(data, dict):

        raise WebSocketAuthError(
            4400,
            "Invalid authentication format"
        )

    if data.get("type") != "auth":

        raise WebSocketAuthError(
            4400,
            "Authentication message required"
        )

    token = data.get("token")

    if not isinstance(token, str) or not token.strip():

        raise WebSocketAuthError(
            4401,
            "Access token required"
        )

    # Step 3: Validate the JWT
    try:

        claims = decode_access_token_claims(token)

    except (InvalidTokenError, ValueError, TypeError, OverflowError):

        raise WebSocketAuthError(
            4401,
            "Invalid or expired token"
        ) from None

    user_id = int(claims["sub"])

    # Step 4: Open a short-lived database session
    async with AsyncSessionLocal() as db:

        user = await db.get(User, user_id)

        if user is None:

            raise WebSocketAuthError(
                4401,
                "Invalid user"
            )

        if not user.is_active:

            raise WebSocketAuthError(
                4403,
                "Inactive user account"
            )

        # Step 5: Verify the room
        room = await get_room_by_id(
            db=db,
            room_id=room_id
        )

        if room is None:

            raise WebSocketAuthError(
                4404,
                "Room not found"
            )

        # Step 6: Verify room membership
        membership = await get_membership(
            db=db,
            user_id=user_id,
            room_id=room_id
        )

        if membership is None:

            raise WebSocketAuthError(
                4403,
                "You are not a member of this room"
            )

        # Step 7: Return authenticated identity
        return ConnectedUser(
            user_id=user.id,
            username=user.username,
            expires_at=float(claims["exp"])
        )


async def has_room_access(
    user: ConnectedUser,
    room_id: int
) -> bool:
    """Check whether an existing connection still has access."""

    if user.expires_at <= time.time():

        return False

    async with AsyncSessionLocal() as db:

        account = await db.get(User, user.user_id)

        if account is None or not account.is_active:

            return False

        membership = await get_membership(
            db=db,
            user_id=user.user_id,
            room_id=room_id
        )

        return membership is not None