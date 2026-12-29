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

from app.schemas import (
    WebSocketErrorMessage,
    WebSocketSystemMessage,
    WebSocketAuthSuccess,
)

from app.services.message_service import (
    MessageAccessError,
    MessageValidationError,
    build_error_response,
    save_chat_message,
    validate_chat_message,
)

from app.services.websocket_auth import (
    WebSocketAuthError,
    authenticate_websocket,
    has_room_access,
)


logger = logging.getLogger("uvicorn.error")


router = APIRouter(
    prefix="/ws"
)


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

    # Accept WebSocket transport
    await websocket.accept()

    connected_user = None

    try:

        # Authenticate the user
        connected_user = await authenticate_websocket(
            websocket,
            room_id
        )

        # Create authentication success response
        auth_response = WebSocketAuthSuccess(
            room_id=room_id,
            user_id=connected_user.user_id,
            username=connected_user.username,
            message=f"Welcome {connected_user.username}!"
        )

        # Confirm authentication before live delivery
        await manager.send_personal_message(
            websocket,
            auth_response.model_dump(mode="json")
        )

        # Register the authenticated connection
        manager.connect(
            room_id,
            websocket,
            connected_user
        )

        # Create a system notification
        join_event = WebSocketSystemMessage(
            room_id=room_id,
            message=(
                f"{connected_user.username} "
                "joined the live chat."
            )
        )

        await manager.broadcast(
            room_id=room_id,
            message=join_event.model_dump(mode="json"),
            sender=websocket
        )

        while True:

            # Calculate remaining token lifetime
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

            # Handle disconnection
            if event["type"] == "websocket.disconnect":

                break

            # Reject binary messages
            raw_text = event.get("text")

            if not isinstance(raw_text, str):

                await manager.close_connection(
                    websocket,
                    1003,
                    "JSON text messages required"
                )

                break

            # Ensure connection still exists
            if not manager.is_connected(
                room_id,
                websocket
            ):

                break

            # Validate token expiration
            if connected_user.expires_at <= time.time():

                await manager.close_connection(
                    websocket,
                    4401,
                    "Access token expired"
                )

                break

            # Validate JSON and message schema
            try:

                incoming_message = validate_chat_message(
                    raw_text
                )

            except MessageValidationError as exc:

                await manager.send_personal_message(
                    websocket,
                    build_error_response(exc)
                )

                # Keep connection open
                continue

            # Recheck room membership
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

            if not manager.is_connected(
                room_id,
                websocket
            ):

                break

            # Save the validated message before broadcasting
            try:

                saved_message = await save_chat_message(
                    room_id=room_id,
                    user_id=connected_user.user_id,
                    content=incoming_message.content
                )

            except MessageAccessError:

                await manager.close_connection(
                    websocket,
                    4403,
                    "Room access revoked"
                )

                break

            except SQLAlchemyError as exc:

                logger.error(
                    "Message persistence failed for room %s. "
                    "Database error type: %s",
                    room_id,
                    type(exc).__name__
                )

                error_response = WebSocketErrorMessage(
                    code="MESSAGE_SAVE_FAILED",
                    message=(
                        "Your message could not be confirmed. "
                        "Check the conversation before retrying."
                    )
                )

                await manager.send_personal_message(
                    websocket,
                    error_response.model_dump(
                        mode="json"
                    )
                )

                continue

            # Broadcast saved message to all eligible clients,
            # including the sender
            await manager.broadcast(
                room_id=room_id,
                message=saved_message.model_dump(
                    mode="json"
                )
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

        removed_user = manager.disconnect(
            room_id,
            websocket
        )

        if removed_user is not None:

            try:

                leave_event = WebSocketSystemMessage(
                    room_id=room_id,
                    message=(
                        f"{removed_user.username} "
                        "left the live chat."
                    )
                )

                await manager.broadcast(
                    room_id=room_id,
                    message=leave_event.model_dump(
                        mode="json"
                    )
                )

            except SQLAlchemyError:

                logger.exception(
                    "Could not send leave notification."
                )