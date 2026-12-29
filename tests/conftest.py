import os
import secrets

import pytest

from fastapi.testclient import TestClient

from sqlalchemy import event

from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)


# Use a dedicated JWT secret for this test process
os.environ["SECRET_KEY"] = secrets.token_hex(32)

os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"


# Import application modules after configuring test settings
from app import connection_manager
from app import database
from app import main

from app.routers import rooms
from app.routers import websocket

from app.services import message_service
from app.services import websocket_auth


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Create an isolated FastAPI application test client."""

    # Unique SQLite database for each test
    test_db_path = tmp_path / "test_chat.db"

    database_url = (
        f"sqlite+aiosqlite:///{test_db_path.as_posix()}"
    )

    test_engine = create_async_engine(
        database_url,
        echo=False
    )

    # Enable foreign key enforcement
    event.listen(
        test_engine.sync_engine,
        "connect",
        database.enable_foreign_keys
    )

    # Create a test session factory
    TestSessionLocal = async_sessionmaker(
        bind=test_engine,
        expire_on_commit=False
    )

    # Replace database configuration used by application functions
    monkeypatch.setattr(
        database,
        "engine",
        test_engine
    )

    monkeypatch.setattr(
        database,
        "AsyncSessionLocal",
        TestSessionLocal
    )

    # Replace the engine imported by main.py
    monkeypatch.setattr(
        main,
        "engine",
        test_engine
    )

    # Replace directly imported session factories
    monkeypatch.setattr(
        message_service,
        "AsyncSessionLocal",
        TestSessionLocal
    )

    monkeypatch.setattr(
        websocket_auth,
        "AsyncSessionLocal",
        TestSessionLocal
    )

    # Create an independent connection manager
    test_manager = connection_manager.ConnectionManager()

    monkeypatch.setattr(
        connection_manager,
        "manager",
        test_manager
    )

    monkeypatch.setattr(
        websocket,
        "manager",
        test_manager
    )

    monkeypatch.setattr(
        rooms,
        "manager",
        test_manager
    )

    monkeypatch.setattr(
        main,
        "manager",
        test_manager
    )

    # Run FastAPI lifespan and provide the test client
    with TestClient(main.app) as test_client:

        yield test_client


@pytest.fixture
def register_user(client):
    """Return a helper that registers a test user."""

    def register(
        username,
        email,
        password="TestChatPassword123!"
    ):

        response = client.post(
            "/auth/register",
            json={
                "username": username,
                "email": email,
                "password": password
            }
        )

        assert response.status_code == 201, response.text

        return response.json()

    return register


@pytest.fixture
def login_user(client):
    """Return a helper that logs in and returns a JWT."""

    def login(
        email,
        password="TestChatPassword123!"
    ):

        response = client.post(
            "/auth/login",
            json={
                "email": email,
                "password": password
            }
        )

        assert response.status_code == 200, response.text

        return response.json()["access_token"]

    return login


@pytest.fixture
def user_a(register_user, login_user):
    """Register and authenticate Rari."""

    user = register_user(
        "rari",
        "rari@example.com"
    )

    token = login_user(
        "rari@example.com"
    )

    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "token": token,
        "headers": {
            "Authorization": f"Bearer {token}"
        }
    }


@pytest.fixture
def user_b(register_user, login_user):
    """Register and authenticate Rahul."""

    user = register_user(
        "rahul",
        "rahul@example.com"
    )

    token = login_user(
        "rahul@example.com"
    )

    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "token": token,
        "headers": {
            "Authorization": f"Bearer {token}"
        }
    }


@pytest.fixture
def room(client, user_a):
    """Create a test room owned by Rari."""

    response = client.post(
        "/rooms",
        headers=user_a["headers"],
        json={
            "name": "Python Developers",
            "description": "Test room for Python developers"
        }
    )

    assert response.status_code == 201, response.text

    return response.json()


@pytest.fixture
def shared_room(client, room, user_b):
    """Create a room containing both test users."""

    response = client.post(
        f"/rooms/{room['id']}/join",
        headers=user_b["headers"]
    )

    assert response.status_code == 201, response.text

    return room