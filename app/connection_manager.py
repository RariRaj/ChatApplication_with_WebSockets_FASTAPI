import asyncio
import logging
import time

from fastapi import WebSocket, WebSocketDisconnect

from app.schemas import WebSocketSystemMessage
from app.services.websocket_auth import (
    ConnectedUser,
    has_room_access,
)


logger = logging.getLogger("uvicorn.error")


class ConnectionManager:
    """Manage authenticated room-specific WebSocket connections."""

    def __init__(self):

        self.active_connections: dict[
            int,
            dict[WebSocket, ConnectedUser]
        ] = {}

        self.broadcast_lock = asyncio.Lock()

    def connect(
        self,
        room_id: int,
        websocket: WebSocket,
        user: ConnectedUser
    ) -> None:
        """Register an already authenticated connection."""

        room = self.active_connections.setdefault(
            room_id,
            {}
        )

        room[websocket] = user

        logger.info(
            "User %s connected to room %s. Active connections: %s",
            user.user_id,
            room_id,
            self.get_connection_count()
        )

    def disconnect(
        self,
        room_id: int,
        websocket: WebSocket
    ) -> ConnectedUser | None:
        """Remove a connection from its room."""

        room = self.active_connections.get(room_id)

        if room is None:

            return None

        user = room.pop(websocket, None)

        # Remove empty rooms from memory
        if not room:

            self.active_connections.pop(room_id, None)

        if user is not None:

            logger.info(
                "User %s disconnected from room %s",
                user.user_id,
                room_id
            )

        return user

    def is_connected(
        self,
        room_id: int,
        websocket: WebSocket
    ) -> bool:
        """Check whether a connection is still registered."""

        return websocket in self.active_connections.get(
            room_id,
            {}
        )

    async def send_personal_message(
        self,
        websocket: WebSocket,
        message: dict
    ) -> None:
        """Send a JSON message to one client."""

        await asyncio.wait_for(
            websocket.send_json(message),
            timeout=5
        )

    async def close_connection(
        self,
        websocket: WebSocket,
        code: int,
        reason: str
    ) -> None:
        """Attempt to close a WebSocket safely."""

        try:

            await asyncio.wait_for(
                websocket.close(
                    code=code,
                    reason=reason
                ),
                timeout=2
            )

        except (
            WebSocketDisconnect,
            OSError,
            RuntimeError,
            asyncio.TimeoutError
        ):

            pass

    async def broadcast(
        self,
        room_id: int,
        message: dict,
        sender: WebSocket | None = None
    ) -> None:
        """Broadcast a JSON event within a single room."""

        async with self.broadcast_lock:

            room = self.active_connections.get(
                room_id,
                {}
            )

            connections = list(room.items())

            for connection, user in connections:

                if connection is sender:

                    continue

                if not self.is_connected(
                    room_id,
                    connection
                ):

                    continue

                # Do not deliver messages to expired sessions
                if user.expires_at <= time.time():

                    await self.close_connection(
                        connection,
                        4401,
                        "Access token expired"
                    )

                    continue

                # Verify that the recipient still has access
                if not await has_room_access(
                    user,
                    room_id
                ):

                    await self.close_connection(
                        connection,
                        4403,
                        "Room access revoked"
                    )

                    continue

                # Membership may have changed during database access
                if not self.is_connected(room_id, connection):

                    continue

                try:

                    await self.send_personal_message(
                        connection,
                        message
                    )

                except (
                    WebSocketDisconnect,
                    OSError,
                    RuntimeError,
                    asyncio.TimeoutError
                ):

                    logger.warning(
                        "Message delivery failed for user %s",
                        user.user_id
                    )

                    await self.close_connection(
                        connection,
                        1011,
                        "Message delivery failed"
                    )

    async def remove_user_from_room(
        self,
        room_id: int,
        user_id: int
    ) -> None:
        """Close all live connections for a departing member."""

        async with self.broadcast_lock:

            room = self.active_connections.get(
                room_id,
                {}
            )

            connections = [
                websocket
                for websocket, user in list(room.items())
                if user.user_id == user_id
            ]

            for websocket in connections:

                self.disconnect(room_id, websocket)

                await self.close_connection(
                    websocket,
                    4403,
                    "Room membership removed"
                )

        if connections:

            leave_event = WebSocketSystemMessage(
                room_id=room_id,
                message="A member left the room."
            )

            await self.broadcast(
                room_id=room_id,
                message=leave_event.model_dump(
                    mode="json"
                )
            )

    def get_connection_count(self) -> int:
        """Return the total number of active connections."""

        return sum(
            len(room)
            for room in self.active_connections.values()
        )

    def get_room_connection_count(
        self,
        room_id: int
    ) -> int:
        """Return the number of connections in one room."""

        return len(
            self.active_connections.get(room_id, {})
        )


# Single shared manager instance
manager = ConnectionManager()