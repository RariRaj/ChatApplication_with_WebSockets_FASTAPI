from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path,
    Query,
    status,
)

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User

from app.schemas import MessageHistoryResponse

from app.services.message_service import (
    get_message_history,
)

from app.services.room_service import (
    get_membership,
    get_room_by_id,
)


router = APIRouter(
    prefix="/rooms",
    tags=["Messages"]
)


@router.get(
    "/{room_id}/messages",
    response_model=MessageHistoryResponse
)
async def retrieve_message_history(

    room_id: int = Path(
        ge=1,
        le=9223372036854775807
    ),

    before_id: int | None = Query(
        default=None,
        ge=1,
        le=9223372036854775807
    ),

    limit: int = Query(
        default=20,
        ge=1,
        le=100
    ),

    current_user: User = Depends(
        get_current_user
    ),

    db: AsyncSession = Depends(get_db)

):

    # Verify that the room exists
    room = await get_room_by_id(
        db=db,
        room_id=room_id
    )

    if room is None:

        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found"
        )

    # Verify current user membership
    membership = await get_membership(
        db=db,
        user_id=current_user.id,
        room_id=room_id
    )

    if membership is None:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You must be a room member to view messages"
        )

    return await get_message_history(
        db=db,
        room_id=room_id,
        before_id=before_id,
        limit=limit
    )