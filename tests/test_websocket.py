import time

import pytest

from starlette.websockets import WebSocketDisconnect


def authenticate(websocket, user):
    """Send authentication and verify the response."""

    websocket.send_json({
        "type": "auth",
        "token": user["token"]
    })

    response = websocket.receive_json()

    assert response["type"] == "auth_success"

    assert response["user_id"] == user["id"]

    return response


def test_websocket_authentication(
    client,
    room,
    user_a
):

    room_id = room["id"]

    with client.websocket_connect(
        f"/ws/rooms/{room_id}"
    ) as websocket:

        response = authenticate(
            websocket,
            user_a
        )

        assert response["room_id"] == room_id

        assert response["username"] == "rari"


def test_websocket_invalid_token(client, room):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        websocket.send_json({
            "type": "auth",
            "token": "invalid-test-token"
        })

        with pytest.raises(WebSocketDisconnect) as exc:

            websocket.receive_json()

        assert exc.value.code == 4401


def test_websocket_invalid_authentication_message(
    client,
    room
):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        websocket.send_json({
            "type": "message",
            "content": "Hello"
        })

        with pytest.raises(WebSocketDisconnect) as exc:

            websocket.receive_json()

        assert exc.value.code == 4400


def test_non_member_websocket_access(
    client,
    room,
    user_b
):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        websocket.send_json({
            "type": "auth",
            "token": user_b["token"]
        })

        with pytest.raises(WebSocketDisconnect) as exc:

            websocket.receive_json()

        assert exc.value.code == 4403


def test_websocket_nonexistent_room(
    client,
    user_a
):

    with client.websocket_connect(
        "/ws/rooms/999999"
    ) as websocket:

        websocket.send_json({
            "type": "auth",
            "token": user_a["token"]
        })

        with pytest.raises(WebSocketDisconnect) as exc:

            websocket.receive_json()

        assert exc.value.code == 4404


def test_authenticated_broadcast(
    client,
    shared_room,
    user_a,
    user_b
):

    room_id = shared_room["id"]

    with client.websocket_connect(
        f"/ws/rooms/{room_id}"
    ) as ws_a:

        authenticate(ws_a, user_a)

        with client.websocket_connect(
            f"/ws/rooms/{room_id}"
        ) as ws_b:

            authenticate(ws_b, user_b)

            # Rari receives Rahul's join notification
            notification = ws_a.receive_json()

            assert notification["type"] == "system"

            assert "rahul" in notification["message"]

            # Rari sends a chat message
            ws_a.send_json({
                "type": "message",
                "content": "Hello Rahul!"
            })

            # Sender receives saved message confirmation
            sender_response = ws_a.receive_json()

            # Rahul receives the same saved message
            receiver_response = ws_b.receive_json()

            assert sender_response["type"] == "message"

            assert receiver_response["content"] == "Hello Rahul!"

            assert receiver_response["username"] == "rari"

            assert receiver_response["user_id"] == user_a["id"]

            assert receiver_response["room_id"] == room_id

            assert sender_response["id"] == receiver_response["id"]

            assert "created_at" in receiver_response


def test_invalid_message_keeps_connection_open(
    client,
    room,
    user_a
):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        authenticate(websocket, user_a)

        # Send invalid message
        websocket.send_json({
            "type": "message",
            "content": ""
        })

        error = websocket.receive_json()

        assert error["type"] == "error"

        assert error["code"] == "INVALID_CONTENT"

        # Send valid message through the same connection
        websocket.send_json({
            "type": "message",
            "content": "Connection still works"
        })

        response = websocket.receive_json()

        assert response["type"] == "message"

        assert response["content"] == "Connection still works"


def test_invalid_json(client, room, user_a):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        authenticate(websocket, user_a)

        websocket.send_text("{invalid json}")

        response = websocket.receive_json()

        assert response["type"] == "error"

        assert response["code"] == "INVALID_JSON"


def test_unexpected_sender_fields(
    client,
    room,
    user_a
):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        authenticate(websocket, user_a)

        websocket.send_json({
            "type": "message",
            "content": "Test message",
            "username": "another_user"
        })

        response = websocket.receive_json()

        assert response["type"] == "error"

        assert response["code"] == "EXTRA_FIELDS"


def test_room_isolation(
    client,
    room,
    user_a
):

    second_room_response = client.post(
        "/rooms",
        headers=user_a["headers"],
        json={"name": "AI Engineers"}
    )

    assert second_room_response.status_code == 201

    second_room = second_room_response.json()

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as ws_room_1:

        authenticate(ws_room_1, user_a)

        with client.websocket_connect(
            f"/ws/rooms/{second_room['id']}"
        ) as ws_room_2:

            authenticate(ws_room_2, user_a)

            ws_room_1.send_json({
                "type": "message",
                "content": "Room one message"
            })

            response_1 = ws_room_1.receive_json()

            assert response_1["room_id"] == room["id"]

            # A second message acts as a checkpoint.
            # Room 2 should receive its own message first.
            ws_room_2.send_json({
                "type": "message",
                "content": "Room two message"
            })

            response_2 = ws_room_2.receive_json()

            assert response_2["type"] == "message"

            assert response_2["room_id"] == second_room["id"]

            assert response_2["content"] == "Room two message"


def test_connection_cleanup(client, room, user_a):

    with client.websocket_connect(
        f"/ws/rooms/{room['id']}"
    ) as websocket:

        authenticate(websocket, user_a)

        # Allow the endpoint to finish registering the connection
        for _ in range(50):

            count = client.get(
                "/connections"
            ).json()["active_connections"]

            if count == 1:
                break

            time.sleep(0.02)

        assert count == 1

    # Verify that the server removes the closed connection
    for _ in range(50):

        count = client.get(
            "/connections"
        ).json()["active_connections"]

        if count == 0:
            break

        time.sleep(0.02)

    assert count == 0