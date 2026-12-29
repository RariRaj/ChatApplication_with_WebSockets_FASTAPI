def send_test_messages(
    client,
    room_id,
    token,
    count
):
    """Send messages through the actual WebSocket endpoint."""

    saved_messages = []

    with client.websocket_connect(
        f"/ws/rooms/{room_id}"
    ) as websocket:

        websocket.send_json({
            "type": "auth",
            "token": token
        })

        auth_response = websocket.receive_json()

        assert auth_response["type"] == "auth_success"

        for number in range(1, count + 1):

            websocket.send_json({
                "type": "message",
                "content": f"Message {number}"
            })

            response = websocket.receive_json()

            assert response["type"] == "message"

            saved_messages.append(response)

    return saved_messages


def test_empty_message_history(
    client,
    room,
    user_a
):

    response = client.get(
        f"/rooms/{room['id']}/messages",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    data = response.json()

    assert data["messages"] == []

    assert data["has_more"] is False

    assert data["next_before_id"] is None


def test_message_persistence(
    client,
    room,
    user_a
):

    saved = send_test_messages(
        client,
        room["id"],
        user_a["token"],
        3
    )

    response = client.get(
        f"/rooms/{room['id']}/messages",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    messages = response.json()["messages"]

    assert len(messages) == 3

    assert messages[0]["content"] == "Message 1"

    assert messages[2]["content"] == "Message 3"

    assert messages[0]["id"] == saved[0]["id"]

    assert messages[0]["created_at"] == saved[0]["created_at"]


def test_cursor_pagination(
    client,
    room,
    user_a
):

    send_test_messages(
        client,
        room["id"],
        user_a["token"],
        5
    )

    url = f"/rooms/{room['id']}/messages"

    first_page = client.get(
        url,
        headers=user_a["headers"],
        params={"limit": 2}
    ).json()

    assert first_page["has_more"] is True

    assert [
        message["content"]
        for message in first_page["messages"]
    ] == [
        "Message 4",
        "Message 5"
    ]

    second_page = client.get(
        url,
        headers=user_a["headers"],
        params={
            "limit": 2,
            "before_id": first_page["next_before_id"]
        }
    ).json()

    assert [
        message["content"]
        for message in second_page["messages"]
    ] == [
        "Message 2",
        "Message 3"
    ]

    third_page = client.get(
        url,
        headers=user_a["headers"],
        params={
            "limit": 2,
            "before_id": second_page["next_before_id"]
        }
    ).json()

    assert len(third_page["messages"]) == 1

    assert third_page["messages"][0]["content"] == "Message 1"

    assert third_page["has_more"] is False

    assert third_page["next_before_id"] is None

    all_messages = (
        first_page["messages"]
        + second_page["messages"]
        + third_page["messages"]
    )

    message_ids = [
        message["id"]
        for message in all_messages
    ]

    assert len(set(message_ids)) == 5


def test_history_requires_authentication(
    client,
    room
):

    response = client.get(
        f"/rooms/{room['id']}/messages"
    )

    assert response.status_code == 401


def test_non_member_history_rejected(
    client,
    room,
    user_b
):

    response = client.get(
        f"/rooms/{room['id']}/messages",
        headers=user_b["headers"]
    )

    assert response.status_code == 403


def test_invalid_history_limit(
    client,
    room,
    user_a
):

    response = client.get(
        f"/rooms/{room['id']}/messages",
        headers=user_a["headers"],
        params={"limit": 101}
    )

    assert response.status_code == 422


def test_invalid_history_cursor(
    client,
    room,
    user_a
):

    response = client.get(
        f"/rooms/{room['id']}/messages",
        headers=user_a["headers"],
        params={"before_id": -1}
    )

    assert response.status_code == 422


def test_offline_message_retrieval(
    client,
    shared_room,
    user_a,
    user_b
):

    room_id = shared_room["id"]

    # Rari sends messages while Rahul is offline
    send_test_messages(
        client,
        room_id,
        user_a["token"],
        3
    )

    # Rahul retrieves history later
    response = client.get(
        f"/rooms/{room_id}/messages",
        headers=user_b["headers"]
    )

    assert response.status_code == 200

    messages = response.json()["messages"]

    assert len(messages) == 3

    assert all(
        message["user_id"] == user_a["id"]
        for message in messages
    )


def test_message_history_room_isolation(
    client,
    room,
    user_a
):

    second_room_response = client.post(
        "/rooms",
        headers=user_a["headers"],
        json={"name": "Separate Room"}
    )

    assert second_room_response.status_code == 201

    second_room = second_room_response.json()

    send_test_messages(
        client,
        room["id"],
        user_a["token"],
        3
    )

    response = client.get(
        f"/rooms/{second_room['id']}/messages",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    assert response.json()["messages"] == []


def test_invalid_message_is_not_saved(
    client,
    room,
    user_a
):

    room_id = room["id"]

    with client.websocket_connect(
        f"/ws/rooms/{room_id}"
    ) as websocket:

        websocket.send_json({
            "type": "auth",
            "token": user_a["token"]
        })

        assert websocket.receive_json()["type"] == "auth_success"

        websocket.send_json({
            "type": "message",
            "content": "   "
        })

        error = websocket.receive_json()

        assert error["type"] == "error"

    response = client.get(
        f"/rooms/{room_id}/messages",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    assert response.json()["messages"] == []