import asyncio

import websockets
from websockets.exceptions import ConnectionClosed


async def send_messages(websocket):
    """Read user input and send messages."""

    while True:

        message = await asyncio.to_thread(
            input,
            "You: "
        )

        message = message.strip()

        if message.lower() == "exit":

            await websocket.close()

            break

        if not message:
            continue

        await websocket.send(message)


async def receive_messages(websocket):
    """Continuously receive messages from the server."""

    async for message in websocket:

        print(f"\n{message}")


async def chat_client():

    uri = "ws://127.0.0.1:8000/ws"

    try:

        async with websockets.connect(uri) as websocket:

            print("Connected to the chat server.")
            print("Type 'exit' to disconnect.")

            # Create independent asynchronous tasks
            send_task = asyncio.create_task(
                send_messages(websocket)
            )

            receive_task = asyncio.create_task(
                receive_messages(websocket)
            )

            # Wait until either task finishes
            done, pending = await asyncio.wait(
                {send_task, receive_task},
                return_when=asyncio.FIRST_COMPLETED
            )

            # Cancel remaining tasks
            for task in pending:
                task.cancel()

            await asyncio.gather(
                *pending,
                return_exceptions=True
            )

            # Propagate any unexpected task errors
            for task in done:
                task.result()

    except ConnectionClosed:

        print("\nConnection closed by the server.")

    except OSError:

        print("\nUnable to connect to the server.")

    except EOFError:

        print("\nInput stream closed.")

    finally:

        print("\nDisconnected from the chat server.")


if __name__ == "__main__":

    asyncio.run(chat_client())