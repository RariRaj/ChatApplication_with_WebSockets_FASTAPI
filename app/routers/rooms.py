from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    status,
)

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.connection_manager import manager
from app.database import get_db
from app.dependencies import get_current_user
from app.models import Room, User

from app.schemas import (
    RoomCreate,
    RoomResponse,
    RoomListResponse,
    RoomMembershipResponse,
    RoomMemberResponse,
    SuccessResponse,
)

from app.services.room_service import (
    add_room_member,
    create_room_with_owner,
    get_membership,
    get_room_by_id,
    get_room_members,
    get_rooms,
    remove_room_member,
)


router = APIRouter(
    prefix="/rooms",
    tags=["Chat Rooms"]
)


# Reusable dependency to verify room existence
async def get_existing_room(
    room_id: int = Path(
        ge=1,
        le=9223372036854775807
    ),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> Room:

    room = await get_room_by_id(
        db,
        room_id
    )

    if room is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found"
        )

    return room


# 1. Create a new room
@router.post(
    "",
    response_model=RoomResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_room(
    data: RoomCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    try:

        room = await create_room_with_owner(
            db=db,
            name=data.name,
            description=data.description,
            creator_id=current_user.id
        )

        return room

    except IntegrityError:

        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Room creation conflicts with existing data"
        ) from None


# 2. List available rooms
@router.get(
    "",
    response_model=RoomListResponse
)
async def list_rooms(
    page: int = Query(
        default=1,
        ge=1,
        le=1000000
    ),
    page_size: int = Query(
        default=10,
        ge=1,
        le=100
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    rooms, total = await get_rooms(
        db=db,
        page=page,
        page_size=page_size
    )

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "rooms": rooms
    }


# 3. Retrieve a specific room
@router.get(
    "/{room_id}",
    response_model=RoomResponse
)
async def retrieve_room(
    room: Room = Depends(get_existing_room)
):

    return room


# 4. Join an existing room
@router.post(
    "/{room_id}/join",
    response_model=RoomMembershipResponse,
    status_code=status.HTTP_201_CREATED
)
async def join_room(
    room: Room = Depends(get_existing_room),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    membership = await get_membership(
        db=db,
        user_id=current_user.id,
        room_id=room.id
    )

    if membership is not None:

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You are already a member of this room"
        )

    try:

        new_membership = await add_room_member(
            db=db,
            user_id=current_user.id,
            room_id=room.id
        )

        return new_membership

    except IntegrityError:

        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Room membership could not be created"
        ) from None


# 5. Leave a room
@router.delete(
    "/{room_id}/leave",
    response_model=SuccessResponse
)
async def leave_room(
    room: Room = Depends(get_existing_room),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    if room.created_by == current_user.id:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Room creator cannot leave the room"
        )

    membership = await get_membership(
        db=db,
        user_id=current_user.id,
        room_id=room.id
    )

    if membership is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You are not a member of this room"
        )

    room_id = room.id
    user_id = current_user.id

    # Remove permanent database membership
    await remove_room_member(
        db=db,
        membership=membership
    )

    # Remove all live connections belonging to this user
    await manager.remove_user_from_room(
        room_id=room_id,
        user_id=user_id
    )

    return {
        "message": "You have left the room successfully"
    }


# 6. Retrieve room members
@router.get(
    "/{room_id}/members",
    response_model=list[RoomMemberResponse]
)
async def list_room_members(
    room: Room = Depends(get_existing_room),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):

    membership = await get_membership(
        db=db,
        user_id=current_user.id,
        room_id=room.id
    )

    if membership is None:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must be a member of this room"
        )

    return await get_room_members(
        db=db,
        room_id=room.id
    )