def test_create_room(client, user_a):

    response = client.post(
        "/rooms",
        headers=user_a["headers"],
        json={
            "name": "AI Engineers",
            "description": "AI discussion room"
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "AI Engineers"

    assert data["created_by"] == user_a["id"]


def test_room_requires_authentication(client):

    response = client.get("/rooms")

    assert response.status_code == 401


def test_room_creator_is_automatic_member(
    client,
    room,
    user_a
):

    response = client.get(
        f"/rooms/{room['id']}/members",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    members = response.json()

    assert len(members) == 1

    assert members[0]["user_id"] == user_a["id"]

    assert members[0]["username"] == "rari"


def test_duplicate_room(client, room, user_a):

    response = client.post(
        "/rooms",
        headers=user_a["headers"],
        json={
            "name": room["name"]
        }
    )

    assert response.status_code == 409


def test_list_rooms(client, room, user_a):

    response = client.get(
        "/rooms",
        headers=user_a["headers"]
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1

    assert data["rooms"][0]["id"] == room["id"]


def test_room_pagination(client, room, user_a):

    for name in ["AI Engineers", "Machine Learning"]:

        response = client.post(
            "/rooms",
            headers=user_a["headers"],
            json={"name": name}
        )

        assert response.status_code == 201

    response = client.get(
        "/rooms?page=1&page_size=2",
        headers=user_a["headers"]
    )

    data = response.json()

    assert response.status_code == 200

    assert data["total"] == 3

    assert len(data["rooms"]) == 2


def test_room_not_found(client, user_a):

    response = client.get(
        "/rooms/999999",
        headers=user_a["headers"]
    )

    assert response.status_code == 404


def test_join_room(client, room, user_b):

    response = client.post(
        f"/rooms/{room['id']}/join",
        headers=user_b["headers"]
    )

    assert response.status_code == 201

    data = response.json()

    assert data["user_id"] == user_b["id"]

    assert data["room_id"] == room["id"]


def test_duplicate_membership(
    client,
    shared_room,
    user_b
):

    response = client.post(
        f"/rooms/{shared_room['id']}/join",
        headers=user_b["headers"]
    )

    assert response.status_code == 409


def test_non_member_cannot_view_members(
    client,
    room,
    user_b
):

    response = client.get(
        f"/rooms/{room['id']}/members",
        headers=user_b["headers"]
    )

    assert response.status_code == 403


def test_room_creator_cannot_leave(
    client,
    room,
    user_a
):

    response = client.delete(
        f"/rooms/{room['id']}/leave",
        headers=user_a["headers"]
    )

    assert response.status_code == 403


def test_member_can_leave(
    client,
    shared_room,
    user_b
):

    room_id = shared_room["id"]

    response = client.delete(
        f"/rooms/{room_id}/leave",
        headers=user_b["headers"]
    )

    assert response.status_code == 200

    response = client.get(
        f"/rooms/{room_id}/members",
        headers=user_b["headers"]
    )

    assert response.status_code == 403