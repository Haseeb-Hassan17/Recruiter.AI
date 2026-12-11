"""Current-user endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.security import CurrentUser, get_current_user

router = APIRouter(tags=["auth"])


@router.get("/me", response_model=CurrentUser)
async def read_me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    """Return the identity of the authenticated user."""
    return user
