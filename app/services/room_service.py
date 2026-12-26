from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Room, RoomMember, User


async def get_room_by_id(
    db: AsyncSession,
    room_id: int
) -> Room | None:
    """Retrieve a room using its primary key."""

    return await db.get(Room, room_id)


async def get_membership(
    db: AsyncSession,
    user_id: int,
    room_id: int
) -> RoomMember | None:
    """Retrieve a user's membership in a specific room."""

    return await db.get(
        RoomMember,
        (user_id, room_id)
    )


async def create_room_with_owner(
    db: AsyncSession,
    name: str,
    description: str | None,
    creator_id: int
) -> Room:
    """Create a room and add its creator as a member."""

    new_room = Room(
        name=name,
        description=description,
        created_by=creator_id
    )

    db.add(new_room)

    # Generate the room ID without committing
    await db.flush()

    # Automatically add the room creator as a member
    membership = RoomMember(
        user_id=creator_id,
        room_id=new_room.id
    )

    db.add(membership)

    # Save both records in the same transaction
    await db.commit()

    await db.refresh(new_room)

    return new_room


async def get_rooms(
    db: AsyncSession,
    page: int,
    page_size: int
) -> tuple[list[Room], int]:
    """Retrieve a paginated collection of rooms."""

    offset = (page - 1) * page_size

    # Count all available rooms
    count_statement = select(
        func.count()
    ).select_from(Room)

    total = await db.scalar(count_statement)

    # Retrieve the requested page
    statement = (
        select(Room)
        .order_by(Room.id.desc())
        .offset(offset)
        .limit(page_size)
    )

    result = await db.execute(statement)

    rooms = list(result.scalars().all())

    return rooms, total or 0


async def add_room_member(
    db: AsyncSession,
    user_id: int,
    room_id: int
) -> RoomMember:
    """Create a room membership."""

    membership = RoomMember(
        user_id=user_id,
        room_id=room_id
    )

    db.add(membership)

    await db.commit()

    await db.refresh(membership)

    return membership


async def remove_room_member(
    db: AsyncSession,
    membership: RoomMember
) -> None:
    """Remove an existing room membership."""

    await db.delete(membership)

    await db.commit()


async def get_room_members(
    db: AsyncSession,
    room_id: int
) -> list[dict]:
    """Retrieve public information about room members."""

    statement = (
        select(
            User.id.label("user_id"),
            User.username,
            RoomMember.joined_at
        )
        .select_from(RoomMember)
        .join(
            User,
            User.id == RoomMember.user_id
        )
        .where(
            RoomMember.room_id == room_id
        )
        .order_by(
            RoomMember.joined_at,
            User.id
        )
    )

    result = await db.execute(statement)

    return [
        dict(row)
        for row in result.mappings().all()
    ]