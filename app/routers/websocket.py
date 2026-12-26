import asyncio
import logging
import time

from fastapi import (
    APIRouter,
    Path,
    WebSocket,
    WebSocketDisconnect,
)

from sqlalchemy.exc import SQLAlchemyError

from app.connection_manager import manager

from app.services.websocket_auth import (
    WebSocketAuthError,
    authenticate_websocket,
    has_room_access,
)


logger = logging.getLogger("uvicorn.error")


router = APIRouter(
    prefix="/ws"
)


# Allowed browser origins for local development
ALLOWED_ORIGINS = {
    "http://127.0.0.1:8000",
    "http://localhost:8000",
}


@router.websocket("/rooms/{room_id}")
async def room_websocket(
    websocket: WebSocket,
    room_id: int = Path(
        ge=1,
        le=9223372036854775807
    )
):

    # Validate browser origin
    origin = websocket.headers.get("origin")

    if origin is not None and origin not in ALLOWED_ORIGINS:

        await websocket.close(code=1008)

        return

    # Accept the WebSocket transport connection
    await websocket.accept()

    connected_user = None

    try:

        # Authenticate the user and verify room membership
        connected_user = await authenticate_websocket(
            websocket,
            room_id
        )

        # Register the authenticated connection
        manager.connect(
            room_id,
            websocket,
            connected_user
        )

        # Send a private authentication confirmation
        await manager.send_personal_message(
            websocket,
            {
                "type": "auth_success",
                "room_id": room_id,
                "user_id": connected_user.user_id,
                "username": connected_user.username,
                "message": (
                    f"Welcome {connected_user.username}!"
                )
            }
        )

        # Notify other clients in the same room
        await manager.broadcast(
            room_id=room_id,
            message={
                "type": "system",
                "room_id": room_id,
                "message": (
                    f"{connected_user.username} "
                    "joined the live chat."
                )
            },
            sender=websocket
        )

        # Continuously receive chat messages
        while True:

            remaining_time = (
                connected_user.expires_at - time.time()
            )

            if remaining_time <= 0:

                await manager.close_connection(
                    websocket,
                    4401,
                    "Access token expired"
                )

                break

            try:

                # Wake periodically to recheck permissions
                event = await asyncio.wait_for(
                    websocket.receive(),
                    timeout=min(remaining_time, 30)
                )

            except asyncio.TimeoutError:

                if connected_user.expires_at <= time.time():

                    await manager.close_connection(
                        websocket,
                        4401,
                        "Access token expired"
                    )

                    break

                if not await has_room_access(
                    connected_user,
                    room_id
                ):

                    await manager.close_connection(
                        websocket,
                        4403,
                        "Room access revoked"
                    )

                    break

                continue

            # Handle disconnected clients
            if event["type"] == "websocket.disconnect":

                break

            # Accept text messages only
            message = event.get("text")

            if not isinstance(message, str):

                await manager.close_connection(
                    websocket,
                    1008,
                    "Text messages required"
                )

                break

            message = message.strip()

            # Basic message validation
            if not message or len(message) > 2000:

                await manager.send_personal_message(
                    websocket,
                    {
                        "type": "error",
                        "message": (
                            "Message must contain "
                            "1 to 2000 characters."
                        )
                    }
                )

                continue

            # Ensure this connection has not been removed
            if not manager.is_connected(
                room_id,
                websocket
            ):

                break

            # Recheck token expiration before sending
            if connected_user.expires_at <= time.time():

                await manager.close_connection(
                    websocket,
                    4401,
                    "Access token expired"
                )

                break

            # Verify that the sender still belongs to the room
            if not await has_room_access(
                connected_user,
                room_id
            ):

                await manager.close_connection(
                    websocket,
                    4403,
                    "Room access revoked"
                )

                break

            if not manager.is_connected(room_id, websocket):

                break

            # Broadcast using authenticated identity
            await manager.broadcast(
                room_id=room_id,
                message={
                    "type": "message",
                    "room_id": room_id,
                    "user_id": connected_user.user_id,
                    "username": connected_user.username,
                    "content": message
                },
                sender=websocket
            )

    except WebSocketAuthError as exc:

        await manager.close_connection(
            websocket,
            exc.code,
            exc.reason
        )

    except (WebSocketDisconnect, OSError):

        logger.info("WebSocket connection ended.")

    except SQLAlchemyError:

        logger.exception(
            "Database error during WebSocket operation."
        )

        await manager.close_connection(
            websocket,
            1011,
            "Database unavailable"
        )

    except (asyncio.TimeoutError, RuntimeError):

        logger.warning(
            "WebSocket communication interrupted."
        )

        await manager.close_connection(
            websocket,
            1011,
            "Connection interrupted"
        )

    finally:

        # Remove the connection from the manager
        removed_user = manager.disconnect(
            room_id,
            websocket
        )

        # Notify remaining clients
        if removed_user is not None:

            try:

                await manager.broadcast(
                    room_id=room_id,
                    message={
                        "type": "system",
                        "room_id": room_id,
                        "message": (
                            f"{removed_user.username} "
                            "left the live chat."
                        )
                    }
                )

            except SQLAlchemyError:

                logger.exception(
                    "Could not send leave notification."
                )