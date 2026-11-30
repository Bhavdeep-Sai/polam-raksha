import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.security import decode_access_token
from app.db import collections
from app.db.mongo import get_db
from app.modules.users.models import User, UserRole

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Validate Bearer JWT and return the authenticated active User."""
    if credentials is None or not credentials.credentials:
        raise AppError(
            code="not_authenticated",
            message="Authentication credentials were not provided",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_access_token(credentials.credentials, settings)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.InvalidTokenError, KeyError, ValueError) as exc:
        raise AppError(
            code="invalid_token",
            message="Invalid or expired access token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        ) from exc

    user_doc = await db[collections.USERS].find_one({"_id": str(user_id)})
    user = User.from_mongo(user_doc)
    if user is None or not user.is_active:
        raise AppError(
            code="inactive_or_missing_user",
            message="Authenticated user is inactive or does not exist",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user


async def get_optional_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    db: Annotated[AsyncDatabase[dict[str, Any]], Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User | None:
    """Return the authenticated active User if a Bearer token is supplied, else None."""
    if credentials is None or not credentials.credentials:
        return None
    return await get_current_user(credentials=credentials, db=db, settings=settings)


def require_roles(*allowed_roles: UserRole) -> Callable[[User], Awaitable[User]]:
    """Return a FastAPI dependency enforcing that current_user has one of allowed_roles."""

    async def _check_role(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in allowed_roles:
            raise AppError(
                code="forbidden_role",
                message="You do not have permission to perform this action",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _check_role


async def authorize_farmer_access(
    *,
    farmer_id: uuid.UUID,
    current_user: User,
    db: AsyncDatabase[dict[str, Any]],
) -> User:
    """Enforce farmer ownership or explicit active operator assisted-access."""
    if current_user.role == UserRole.FARMER:
        if current_user.id != farmer_id:
            raise AppError(
                code="forbidden_farmer_resource",
                message="Farmers can only access their own resources",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    if current_user.role == UserRole.OPERATOR:
        assignment = await db[collections.ASSISTED_ACCESS_RELATIONSHIPS].find_one(
            {
                "operator_id": str(current_user.id),
                "farmer_id": str(farmer_id),
                "is_active": True,
                "revoked_at": None,
            }
        )
        if assignment is None:
            raise AppError(
                code="operator_not_assigned",
                message="Operator is not authorized to assist this farmer",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        farmer_doc = await db[collections.USERS].find_one(
            {"_id": str(farmer_id), "role": UserRole.FARMER.value}
        )
        farmer = User.from_mongo(farmer_doc)
        if farmer is None:
            raise AppError(
                code="farmer_not_found",
                message="Target farmer was not found",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return farmer

    raise AppError(
        code="forbidden_role",
        message="This action requires farmer ownership or operator assisted-access",
        status_code=status.HTTP_403_FORBIDDEN,
    )
