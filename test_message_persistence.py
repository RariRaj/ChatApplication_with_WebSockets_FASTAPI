import asyncio
import tempfile

from pathlib import Path
from unittest.mock import patch

from sqlalchemy import event, func, select

from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.database import Base, enable_foreign_keys

from app.models import (
    Message,
    Room,
    RoomMember,
    User,
)

from app.services.message_service import (
    MessageAccessError,
    get_message_history,
    save_chat_message,
)


async def run_tests():

    with tempfile.TemporaryDirectory() as temp_dir:

        db_path = Path(temp_dir) / "test_chat.db"

        engine = create_async_engine(
            f"sqlite+aiosqlite:///{db_path.as_posix()}"
        )

        event.listen(
            engine.sync_engine,
            "connect",
            enable_foreign_keys
        )

        TestSession = async_sessionmaker(
            engine,
            expire_on_commit=False
        )

        try:

            # Create isolated database tables
            async with engine.begin() as connection:

                await connection.run_sync(
                    Base.metadata.create_all
                )

            print("PASS: Temporary database created")

            # Create test users and rooms
            async with TestSession.begin() as db:

                user = User(
                    username="test_user",
                    email="test@example.com",
                    hashed_password="test-only-placeholder"
                )

                other_user = User(
                    username="other_user",
                    email="other@example.com",
                    hashed_password="test-only-placeholder"
                )

                db.add_all([user, other_user])

                await db.flush()

                room = Room(
                    name="Test Room",
                    created_by=user.id
                )

                another_room = Room(
                    name="Another Room",
                    created_by=user.id
                )

                db.add_all([room, another_room])

                await db.flush()

                db.add_all([

                    RoomMember(
                        user_id=user.id,
                        room_id=room.id
                    ),

                    RoomMember(
                        user_id=user.id,
                        room_id=another_room.id
                    )
                ])

                user_id = user.id

                other_user_id = other_user.id

                room_id = room.id

                another_room_id = another_room.id

            print("PASS: Test users and rooms created")

            # Redirect message writes to our test database
            with patch(
                "app.services.message_service.AsyncSessionLocal",
                TestSession
            ):

                saved_messages = []

                for number in range(1, 6):

                    message = await save_chat_message(
                        room_id=room_id,
                        user_id=user_id,
                        content=f"Message {number}"
                    )

                    saved_messages.append(message)

                assert len(saved_messages) == 5

                assert saved_messages[0].id > 0

                assert saved_messages[0].created_at is not None

                assert (
                    saved_messages[0].created_at.tzinfo
                    is not None
                )

                print("PASS: Messages saved with IDs and timestamps")

                # Save a message in another room
                await save_chat_message(
                    room_id=another_room_id,
                    user_id=user_id,
                    content="Another room message"
                )

                # Verify non-member rejection
                try:

                    await save_chat_message(
                        room_id=room_id,
                        user_id=other_user_id,
                        content="Unauthorised message"
                    )

                except MessageAccessError:

                    print("PASS: Non-member message rejected")

                else:

                    raise AssertionError(
                        "Non-member message was accepted"
                    )

            # Verify stored history
            async with TestSession() as db:

                first_page = await get_message_history(
                    db=db,
                    room_id=room_id,
                    limit=2
                )

                assert [
                    message.content
                    for message in first_page.messages
                ] == [
                    "Message 4",
                    "Message 5"
                ]

                assert first_page.has_more is True

                print("PASS: Latest message page retrieved")

                second_page = await get_message_history(
                    db=db,
                    room_id=room_id,
                    before_id=first_page.next_before_id,
                    limit=2
                )

                assert [
                    message.content
                    for message in second_page.messages
                ] == [
                    "Message 2",
                    "Message 3"
                ]

                print("PASS: Cursor pagination verified")

                third_page = await get_message_history(
                    db=db,
                    room_id=room_id,
                    before_id=second_page.next_before_id,
                    limit=2
                )

                assert len(third_page.messages) == 1

                assert third_page.messages[0].content == "Message 1"

                assert third_page.has_more is False

                assert third_page.next_before_id is None

                print("PASS: Final history page verified")

                # Check room isolation
                other_history = await get_message_history(
                    db=db,
                    room_id=another_room_id
                )

                assert len(other_history.messages) == 1

                assert (
                    other_history.messages[0].content
                    == "Another room message"
                )

                print("PASS: Room isolation verified")

                # Verify there are no duplicate page results
                all_messages = (
                    first_page.messages
                    + second_page.messages
                    + third_page.messages
                )

                message_ids = [
                    message.id
                    for message in all_messages
                ]

                assert len(message_ids) == 5

                assert len(set(message_ids)) == 5

                print("PASS: No duplicate paginated messages")

                total = await db.scalar(
                    select(func.count()).select_from(Message)
                )

                assert total == 6

                print("PASS: Correct database message count")

            # Close existing database connections
            await engine.dispose()

            # Reopen database and confirm records remain
            async with TestSession() as db:

                total = await db.scalar(
                    select(func.count()).select_from(Message)
                )

                assert total == 6

                print("PASS: Database persistence verified")

            print("\nAll message persistence tests passed.")

        finally:

            await engine.dispose()


if __name__ == "__main__":

    asyncio.run(run_tests())