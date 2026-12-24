import asyncio

from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import selectinload

from app.database import Base, enable_foreign_keys
from app.models import Message, Room, RoomMember, User


async def main():

    # Temporary database for testing
    test_engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:"
    )

    event.listen(
        test_engine.sync_engine,
        "connect",
        enable_foreign_keys
    )

    TestSession = async_sessionmaker(
        test_engine,
        expire_on_commit=False
    )

    try:

        # Create test database tables
        async with test_engine.begin() as connection:

            await connection.run_sync(
                Base.metadata.create_all
            )

        print("PASS: Database tables created")

        # Create a sample user, room and message
        async with TestSession.begin() as session:

            user = User(
                username="test_user",
                email="test@example.com",
                hashed_password="test-only-placeholder"
            )

            session.add(user)

            await session.flush()

            room = Room(
                name="Test Room",
                created_by=user.id
            )

            session.add(room)

            await session.flush()

            membership = RoomMember(
                user_id=user.id,
                room_id=room.id
            )

            message = Message(
                user_id=user.id,
                room_id=room.id,
                content="Hello from test database"
            )

            session.add_all([membership, message])

            user_id = user.id
            room_id = room.id

        print("PASS: Valid records inserted")

        # Verify ORM relationships
        async with TestSession() as session:

            statement = select(Message).options(
                selectinload(Message.sender),
                selectinload(Message.room)
            )

            result = await session.execute(statement)

            saved_message = result.scalar_one()

            assert saved_message.sender.username == "test_user"

            assert saved_message.room.name == "Test Room"

            print("PASS: ORM relationships verified")

        # Test duplicate and invalid records
        invalid_records = [

            (
                "Duplicate username",
                User(
                    username="test_user",
                    email="other@example.com",
                    hashed_password="test-only-placeholder"
                )
            ),

            (
                "Duplicate email",
                User(
                    username="other_user",
                    email="test@example.com",
                    hashed_password="test-only-placeholder"
                )
            ),

            (
                "Duplicate room name",
                Room(
                    name="Test Room",
                    created_by=user_id
                )
            ),

            (
                "Duplicate membership",
                RoomMember(
                    user_id=user_id,
                    room_id=room_id
                )
            ),

            (
                "Invalid foreign key",
                Message(
                    user_id=999999,
                    room_id=room_id,
                    content="Invalid user"
                )
            ),

            (
                "Empty message",
                Message(
                    user_id=user_id,
                    room_id=room_id,
                    content="   "
                )
            ),

            (
                "Message exceeding 2000 characters",
                Message(
                    user_id=user_id,
                    room_id=room_id,
                    content="A" * 2001
                )
            )
        ]

        for test_name, record in invalid_records:

            try:

                async with TestSession.begin() as session:

                    session.add(record)

                    await session.flush()

            except IntegrityError:

                print(f"PASS: {test_name} rejected")

            else:

                raise AssertionError(
                    f"FAILED: {test_name} was accepted"
                )

        print("\nAll database model tests passed.")

    finally:

        await test_engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())