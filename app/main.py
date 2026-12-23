from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pathlib import Path
from fastapi.responses import FileResponse

app = FastAPI(
    title="Real-Time Chat Application",
    description="A real-time chat backend using FastAPI and WebSockets.",
    version="1.0.0"
)
# Base directory of the application
BASE_DIR = Path(__file__).resolve().parent

@app.get("/", tags=["General"])
async def root():
    return {
        "message": "Welcome to the Real-Time Chat Application"
    }


@app.get("/health", tags=["General"])
async def health_check():
    return {
        "status": "healthy"
    }


# Serve the chat interface
@app.get("/chat", tags=["Chat"], response_class=FileResponse)
async def chat_page():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):

    await websocket.accept()

    print("Client connected")

    try:
        while True:
            message = await websocket.receive_text()

            print(f"Received message: {message}")

            await websocket.send_text(
                f"You sent: {message}"
            )

    except WebSocketDisconnect:
        print("Client disconnected")