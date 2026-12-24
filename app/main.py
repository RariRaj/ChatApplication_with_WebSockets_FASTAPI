import logging
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app.connection_manager import ConnectionManager


logger = logging.getLogger("uvicorn.error")


app = FastAPI(
    title="Real-Time Chat Application",
    description="A real-time chat backend using FastAPI and WebSockets.",
    version="1.0.0"
)


BASE_DIR = Path(__file__).resolve().parent


# Shared connection manager
manager = ConnectionManager()


# Root endpoint
@app.get("/", tags=["General"])
async def root():
    return {
        "message": "Welcome to the Real-Time Chat Application"
    }


# Health check endpoint
@app.get("/health", tags=["General"])
async def health_check():
    return {
        "status": "healthy"
    }


# Browser chat interface
@app.get("/chat", tags=["Chat"], response_class=FileResponse)
async def chat_page():
    return FileResponse(BASE_DIR / "static" / "index.html")


# Active connection count
@app.get("/connections", tags=["Chat"])
async def get_connections():
    return {
        "active_connections": manager.get_connection_count()
    }


# WebSocket endpoint
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):

    # Accept and register the connection
    client_id = await manager.connect(websocket)

    try:

        # Send a personal welcome message
        await manager.send_personal_message(
            f"[SYSTEM] Welcome! You are Client {client_id}",
            websocket
        )

        # Notify other clients about the new connection
        await manager.broadcast(
            f"[SYSTEM] Client {client_id} joined the chat.",
            sender=websocket
        )

        # Continuously receive messages
        while True:

            message = await websocket.receive_text()

            message = message.strip()

            # Basic server-side validation
            if not message:

                await manager.send_personal_message(
                    "[SYSTEM] Empty messages are not allowed.",
                    websocket
                )

                continue

            # Broadcast the message to other clients
            await manager.broadcast(
                f"Client {client_id}: {message}",
                sender=websocket
            )

    except (WebSocketDisconnect, OSError):

        logger.info(
            "WebSocket disconnected for Client %s",
            client_id
        )

    finally:

        # Remove the disconnected client
        removed_client_id = manager.disconnect(websocket)

        # Notify the remaining clients
        if removed_client_id is not None:

            await manager.broadcast(
                f"[SYSTEM] Client {removed_client_id} left the chat."
            )