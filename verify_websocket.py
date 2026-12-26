import asyncio
import json

from getpass import getpass

import websockets
from websockets.exceptions import ConnectionClosed


async def verify_connection():

    room_id = input("Enter room ID: ").strip()

    token = getpass("Enter your JWT access token: ").strip()

    uri = f"ws://127.0.0.1:8000/ws/rooms/{room_id}"

    try:

        async with websockets.connect(uri) as websocket:

            print("WebSocket transport connected.")

            # Send authentication information
            await websocket.send(
                json.dumps({
                    "type": "auth",
                    "token": token
                })
            )

            # Wait for server confirmation
            response = await asyncio.wait_for(
                websocket.recv(),
                timeout=10
            )

            data = json.loads(response)

            print("\nServer response:")

            print(
                json.dumps(
                    data,
                    indent=4
                )
            )

            if data.get("type") == "auth_success":

                print("\nAuthentication successful!")

                print(
                    f"Username: {data['username']}"
                )

                print(
                    f"Room ID: {data['room_id']}"
                )

                print(
                    "\nKeeping the connection open for 20 seconds..."
                )

                try:

                    async with asyncio.timeout(20):

                        async for message in websocket:

                            print(
                                json.dumps(
                                    json.loads(message),
                                    indent=4
                                )
                            )

                except TimeoutError:

                    print("\nVerification completed.")

    except ConnectionClosed as exc:

        print("\nConnection closed by server.")

        if exc.rcvd is not None:

            print(f"Close code: {exc.rcvd.code}")

            print(f"Reason: {exc.rcvd.reason}")

    except asyncio.TimeoutError:

        print("Server response timed out.")

    except OSError:

        print("Unable to connect to the server.")


if __name__ == "__main__":

    asyncio.run(verify_connection())