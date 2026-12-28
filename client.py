import asyncio
import json

from getpass import getpass

import httpx
import websockets

from websockets.exceptions import ConnectionClosed


HTTP_BASE_URL = "http://127.0.0.1:8000"

WS_BASE_URL = "ws://127.0.0.1:8000"


async def login(
    client: httpx.AsyncClient
) -> str | None:
    """Authenticate the user and return a JWT."""

    email = input("Email: ").strip()

    password = getpass("Password: ")

    response = await client.post(
        "/auth/login",
        json={
            "email": email,
            "password": password
        }
    )

    if response.status_code != 200:

        print("Login failed. Check your credentials.")

        return None

    data = response.json()

    print("\nLogin successful.")

    return data["access_token"]


async def list_rooms(
    client: httpx.AsyncClient,
    token: str
):
    """Display available chat rooms."""

    response = await client.get(
        "/rooms",
        params={
            "page": 1,
            "page_size": 100
        },
        headers={
            "Authorization": f"Bearer {token}"
        }
    )

    response.raise_for_status()

    data = response.json()

    print("\nAVAILABLE ROOMS")

    print("-" * 40)

    for room in data["rooms"]:

        print(
            f"{room['id']} - {room['name']}"
        )

    print("-" * 40)


async def send_messages(websocket):
    """Send structured JSON messages."""

    while True:

        message = await asyncio.to_thread(
            input,
            "You: "
        )

        message = message.strip()

        if message.lower() == "exit":

            await websocket.close(
                code=1000,
                reason="User disconnected"
            )

            break

        if not message:

            print("Message cannot be empty.")

            continue

        if len(message) > 2000:

            print(
                "Maximum message length is 2000 characters."
            )

            continue

        payload = {
            "type": "message",
            "content": message
        }

        await websocket.send(
            json.dumps(
                payload,
                ensure_ascii=False
            )
        )


async def receive_messages(websocket):
    """Receive structured server events."""

    async for raw_message in websocket:

        data = json.loads(raw_message)

        event_type = data.get("type")

        if event_type == "message":

            print(
                f"\n{data['username']}: "
                f"{data['content']}"
            )

        elif event_type == "system":

            print(f"\n[SYSTEM] {data['message']}")

        elif event_type == "error":

            print(f"\n[ERROR] {data['message']}")


async def chat_client():

    try:

        async with httpx.AsyncClient(
            base_url=HTTP_BASE_URL
        ) as client:

            token = await login(client)

            if token is None:

                return

            await list_rooms(client, token)

        room_id = int(
            input("\nEnter room ID: ")
        )

        uri = f"{WS_BASE_URL}/ws/rooms/{room_id}"

        async with websockets.connect(uri) as websocket:

            # Send authentication message
            await websocket.send(
                json.dumps({
                    "type": "auth",
                    "token": token
                })
            )

            # Wait for authentication confirmation
            response = await asyncio.wait_for(
                websocket.recv(),
                timeout=10
            )

            data = json.loads(response)

            if data.get("type") != "auth_success":

                print("Authentication failed.")

                return

            print(f"\n{data['message']}")

            print(f"Connected to Room {room_id}")

            print("Type 'exit' to disconnect.\n")

            # Start concurrent sending and receiving
            send_task = asyncio.create_task(
                send_messages(websocket)
            )

            receive_task = asyncio.create_task(
                receive_messages(websocket)
            )

            done, pending = await asyncio.wait(
                {send_task, receive_task},
                return_when=asyncio.FIRST_COMPLETED
            )

            for task in pending:
                task.cancel()

            await asyncio.gather(
                *pending,
                return_exceptions=True
            )

            for task in done:
                task.result()

    except ConnectionClosed as exc:

        if exc.rcvd is not None:

            print(f"\nClose code: {exc.rcvd.code}")

            print(f"Reason: {exc.rcvd.reason}")

        else:

            print("\nConnection lost.")

    except httpx.HTTPError as exc:

        print(f"\nHTTP request failed: {exc}")

    except asyncio.TimeoutError:

        print("\nServer response timed out.")

    except (OSError, ValueError):

        print("\nCheck server availability and room ID.")

    except EOFError:

        print("\nInput stream closed.")

    finally:

        print("\nChat session ended.")


if __name__ == "__main__":

    asyncio.run(chat_client())