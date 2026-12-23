from fastapi import FastAPI


app = FastAPI(
    title="Real-Time Chat Application",
    description="A real-time chat backend using FastAPI and WebSockets.",
    version="1.0.0"
)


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