from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse

from app.connection_manager import ConnectionManager


app = FastAPI(
    title="Real-Time Chat Application",
    description="A real-time chat backend using FastAPI and WebSockets.",
    version="1.0.0"
)


# Base directory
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


# Serve the chat interface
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
    await manager.connect(websocket)

    try:
        while True:

            # Receive a message
            message = await websocket.receive_text()

            print(f"Received message: {message}")

            # Send a personal response
            await manager.send_personal_message(
                f"You sent: {message}",
                websocket
            )

    except WebSocketDisconnect:
        print("WebSocket disconnection detected")

    finally:
        # Always remove the connection
        manager.disconnect(websocket)