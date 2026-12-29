import pytest


def test_health_endpoint(client):

    response = client.get("/health")

    assert response.status_code == 200

    assert response.json()["status"] == "healthy"


def test_database_health(client):

    response = client.get("/health/database")

    assert response.status_code == 200

    assert response.json()["database"] == "connected"

    assert response.json()["result"] == 1


def test_register_user(client):

    response = client.post(
        "/auth/register",
        json={
            "username": "Rari",
            "email": "rari@example.com",
            "password": "TestChatPassword123!"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["username"] == "rari"

    assert data["email"] == "rari@example.com"

    assert data["is_active"] is True

    assert "password" not in data

    assert "hashed_password" not in data


def test_duplicate_username(client, user_a):

    response = client.post(
        "/auth/register",
        json={
            "username": "RARI",
            "email": "another@example.com",
            "password": "TestChatPassword123!"
        }
    )

    assert response.status_code == 409


def test_duplicate_email(client, user_a):

    response = client.post(
        "/auth/register",
        json={
            "username": "another_user",
            "email": user_a["email"],
            "password": "TestChatPassword123!"
        }
    )

    assert response.status_code == 409


@pytest.mark.parametrize(
    "username,email,password",
    [
        (
            "ra",
            "rari@example.com",
            "TestChatPassword123!"
        ),
        (
            "rari",
            "invalid-email",
            "TestChatPassword123!"
        ),
        (
            "rari",
            "rari@example.com",
            "123"
        ),
        (
            "rari raj",
            "rari@example.com",
            "TestChatPassword123!"
        ),
    ]
)
def test_invalid_registration(
    client,
    username,
    email,
    password
):

    response = client.post(
        "/auth/register",
        json={
            "username": username,
            "email": email,
            "password": password
        }
    )

    assert response.status_code == 422


def test_successful_login(client, user_a):

    response = client.post(
        "/auth/login",
        json={
            "email": user_a["email"],
            "password": "TestChatPassword123!"
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data

    assert data["token_type"] == "bearer"

    assert data["expires_in"] == 1800


def test_wrong_password(client, user_a):

    response = client.post(
        "/auth/login",
        json={
            "email": user_a["email"],
            "password": "IncorrectPassword123!"
        }
    )

    assert response.status_code == 401


def test_unregistered_email(client):

    response = client.post(
        "/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "TestChatPassword123!"
        }
    )

    assert response.status_code == 401


def test_authenticated_profile(client, user_a):

    response = client.get(
        "/auth/me",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    assert response.json()["id"] == user_a["id"]

    assert response.json()["username"] == "rari"


def test_profile_without_token(client):

    response = client.get("/auth/me")

    assert response.status_code == 401


def test_profile_invalid_token(client):

    response = client.get(
        "/auth/me",
        headers={
            "Authorization": "Bearer invalid-test-token"
        }
    )

    assert response.status_code == 401