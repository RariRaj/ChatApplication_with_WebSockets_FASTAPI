import logging
from contextlib import asynccontextmanager
from pathlib import Path



from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession


from app.routers import auth,  messages, rooms, websocket
from app.connection_manager import manager
from app.database import (
    check_database_connection,
    create_tables,
    engine,
    get_db,
)


logger = logging.getLogger("uvicorn.error")

@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Application starting...")

    try:

        # Verify database connectivity
        await check_database_connection()

        logger.info("Database connected successfully.")

        # Create missing database tables
        await create_tables()

        logger.info("Database tables verified successfully.")

        yield

    finally:

        # Release database resources
        await engine.dispose()

        logger.info("Database engine disposed.")
app = FastAPI(
    title="Real-Time Chat Application",
    description="A real-time chat backend using FastAPI and WebSockets.",
    version="1.0.0",
    lifespan=lifespan
)


# Register application routers
app.include_router(auth.router)
app.include_router(rooms.router)
app.include_router(messages.router)
app.include_router(websocket.router)

BASE_DIR = Path(__file__).resolve().parent

# Serve frontend static files
app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)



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


@app.get("/health/database", tags=["General"])
async def database_health_check(
    db: AsyncSession = Depends(get_db)
):

    try:

        result = await db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
            "result": result.scalar_one()
        }

    except SQLAlchemyError as exc:

        logger.exception("Database health check failed.")

        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        ) from exc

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


