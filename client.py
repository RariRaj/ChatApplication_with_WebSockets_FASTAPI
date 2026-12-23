import asyncio

import websockets


async def chat_client():

    uri = "ws://127.0.0.1:8000/ws"

    async with websockets.connect(uri) as websocket:

        print("Connected to the WebSocket server")
        print("Type 'exit' to disconnect")

        while True:

            message = await asyncio.to_thread(
                input, "You: "
            )

            if message.lower() == "exit":
                break

            await websocket.send(message)

            response = await websocket.recv()

            print(f"Server: {response}")

    print("Disconnected from server")


if __name__ == "__main__":
    asyncio.run(chat_client())