"""Public auth endpoints. The refresh token travels in an httpOnly cookie."""

from fastapi import APIRouter

from famtasks_common import NotImplementedYetError

router = APIRouter(prefix="/api/users/auth", tags=["auth"])


@router.post("/register")
async def register() -> None:
    raise NotImplementedYetError()


@router.post("/login")
async def login() -> None:
    raise NotImplementedYetError()


@router.post("/refresh")
async def refresh() -> None:
    raise NotImplementedYetError()


@router.post("/logout")
async def logout() -> None:
    raise NotImplementedYetError()


@router.get("/google")
async def google_login() -> None:
    raise NotImplementedYetError()


@router.get("/google/callback")
async def google_callback() -> None:
    raise NotImplementedYetError()
