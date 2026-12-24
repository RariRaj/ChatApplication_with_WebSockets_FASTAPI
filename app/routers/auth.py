from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import ACCESS_TOKEN_EXPIRE_MINUTES
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User

from app.schemas import (
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)

from app.security import (
    DUMMY_HASH,
    create_access_token,
    hash_password,
    verify_password,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


# Register a new user
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED
)
async def register_user(
    data: UserRegister,
    db: AsyncSession = Depends(get_db)
):

    # Hash the supplied password
    hashed_password = await hash_password(
        data.password.get_secret_value()
    )

    # Create a new User object
    new_user = User(
        username=data.username,
        email=data.email,
        hashed_password=hashed_password
    )

    db.add(new_user)

    try:

        await db.commit()

    except IntegrityError:

        await db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email already registered"
        ) from None

    await db.refresh(new_user)

    return new_user


# Login an existing user
@router.post(
    "/login",
    response_model=TokenResponse
)
async def login_user(
    data: UserLogin,
    db: AsyncSession = Depends(get_db)
):

    statement = select(User).where(
        User.email == data.email
    )

    result = await db.execute(statement)

    user = result.scalar_one_or_none()

    # Use a dummy hash when the user does not exist
    stored_hash = (
        user.hashed_password
        if user is not None
        else DUMMY_HASH
    )

    password_valid = await verify_password(
        data.password.get_secret_value(),
        stored_hash
    )

    if user is None or not password_valid:

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account"
        )

    access_token = create_access_token(
        user_id=user.id
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
    }


# Retrieve authenticated user profile
@router.get(
    "/me",
    response_model=UserResponse
)
async def get_my_profile(
    current_user: User = Depends(get_current_user)
):

    return current_user