import asyncio
import logging

from fastapi import WebSocket, WebSocketDisconnect


logger = logging.getLogger("uvicorn.error")


class ConnectionManager:
    """Manage active WebSocket connections."""

    def __init__(self):

        # Map each WebSocket connection to a temporary client ID
        self.active_connections: dict[WebSocket, int] = {}

        # Generate unique temporary client IDs
        self.next_client_id = 1

        # Prevent overlapping broadcasts
        self.broadcast_lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> int:
        """Accept a connection and assign a temporary client ID."""

        await websocket.accept()

        client_id = self.next_client_id

        self.next_client_id += 1

        self.active_connections[websocket] = client_id

        logger.info(
            "Client %s connected. Active connections: %s",
            client_id,
            self.get_connection_count()
        )

        return client_id

    def disconnect(self, websocket: WebSocket) -> int | None:
        """Remove a connection and return its client ID."""

        client_id = self.active_connections.pop(
            websocket,
            None
        )

        if client_id is not None:

            logger.info(
                "Client %s disconnected. Active connections: %s",
                client_id,
                self.get_connection_count()
            )

        return client_id

    async def send_personal_message(
        self,
        message: str,
        websocket: WebSocket
    ) -> None:
        """Send a message to a specific client."""

        await websocket.send_text(message)

    async def broadcast(
        self,
        message: str,
        sender: WebSocket | None = None
    ) -> None:
        """Send a message to all other registered clients."""

        async with self.broadcast_lock:

            failed_connections = []

            for connection in list(self.active_connections):

                # Skip the sender's connection
                if connection is sender:
                    continue

                # Skip connections removed during broadcasting
                if connection not in self.active_connections:
                    continue

                try:

                    await asyncio.wait_for(
                        connection.send_text(message),
                        timeout=5
                    )

                except (
                    WebSocketDisconnect,
                    OSError,
                    RuntimeError,
                    asyncio.TimeoutError
                ):

                    logger.warning(
                        "Failed to deliver message to Client %s",
                        self.active_connections.get(connection)
                    )

                    failed_connections.append(connection)

            # Close failed connections so their endpoints can clean up
            for connection in failed_connections:

                try:

                    await asyncio.wait_for(
                        connection.close(code=1011),
                        timeout=2
                    )

                except (
                    WebSocketDisconnect,
                    OSError,
                    RuntimeError,
                    asyncio.TimeoutError
                ):
                    pass

    def get_connection_count(self) -> int:
        """Return the number of registered connections."""

        return len(self.active_connections)