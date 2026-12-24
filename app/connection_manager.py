from fastapi import WebSocket


class ConnectionManager:
    """Manage active WebSocket connections."""

    def __init__(self):
        # Store all active WebSocket connections
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        """Accept and register a new WebSocket connection."""

        await websocket.accept()

        self.active_connections.append(websocket)

        print(
            f"Client connected. "
            f"Active connections: {self.get_connection_count()}"
        )

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a disconnected WebSocket connection."""

        if websocket in self.active_connections:

            self.active_connections.remove(websocket)

            print(
                f"Client disconnected. "
                f"Active connections: {self.get_connection_count()}"
            )

    async def send_personal_message(
        self,
        message: str,
        websocket: WebSocket
    ) -> None:
        """Send a text message to a specific client."""

        await websocket.send_text(message)

    def get_connection_count(self) -> int:
        """Return the number of registered connections."""

        return len(self.active_connections)