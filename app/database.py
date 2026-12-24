from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


# Project root directory
BASE_DIR = Path(__file__).resolve().parent.parent


# SQLite database file
DATABASE_PATH = BASE_DIR / "chat.db"


# Asynchronous database URL
DATABASE_URL = f"sqlite+aiosqlite:///{DATABASE_PATH.as_posix()}"


# Create the asynchronous database engine
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
)


# Enable SQLite foreign key enforcement
@event.listens_for(engine.sync_engine, "connect")
def enable_foreign_keys(dbapi_connection, connection_record):

    cursor = dbapi_connection.cursor()

    try:
        cursor.execute("PRAGMA foreign_keys=ON")

    finally:
        cursor.close()


# Create the asynchronous session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# Base class for all database models
class Base(DeclarativeBase):
    pass


# Database session dependency for HTTP endpoints
async def get_db() -> AsyncGenerator[AsyncSession, None]:

    async with AsyncSessionLocal() as session:

        yield session


# Verify database connectivity
async def check_database_connection() -> None:

    async with engine.connect() as connection:

        await connection.execute(text("SELECT 1"))


async def create_tables() -> None:
    """Create missing database tables during development."""

    # Import models so SQLAlchemy registers all tables
    from app import models

    async with engine.begin() as connection:

        await connection.run_sync(
            Base.metadata.create_all
        )