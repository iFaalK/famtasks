"""Public auth endpoints. The refresh token travels in an httpOnly cookie."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response, status

from app.config import Settings, get_settings
from app.db import SessionDep
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services import auth as auth_service
from famtasks_common import NotImplementedYetError

PREFIX = "/api/users/auth"
REFRESH_COOKIE = "refresh_token"

router = APIRouter(prefix=PREFIX, tags=["auth"])

SettingsDep = Annotated[Settings, Depends(get_settings)]
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.jwt_refresh_ttl_seconds,
        path=PREFIX,  # sent only to refresh and logout
        httponly=True,
        secure=settings.public_base_url.startswith("https://"),
        samesite="lax",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=PREFIX)


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(
    data: RegisterRequest, response: Response, session: SessionDep, settings: SettingsDep
) -> AuthResponse:
    user = await auth_service.register(session, data)
    refresh_token = await auth_service.issue_refresh_token(session, user, settings)
    _set_refresh_cookie(response, refresh_token, settings)
    return AuthResponse(
        access_token=auth_service.create_user_access_token(user, settings),
        user=UserOut.from_user(user),
    )


@router.post("/login")
async def login(
    data: LoginRequest, response: Response, session: SessionDep, settings: SettingsDep
) -> AuthResponse:
    user = await auth_service.authenticate(session, data.email, data.password)
    refresh_token = await auth_service.issue_refresh_token(session, user, settings)
    _set_refresh_cookie(response, refresh_token, settings)
    return AuthResponse(
        access_token=auth_service.create_user_access_token(user, settings),
        user=UserOut.from_user(user),
    )


@router.post("/refresh")
async def refresh(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    refresh_token: RefreshCookie = None,
) -> TokenResponse:
    user, new_refresh_token = await auth_service.rotate_refresh_token(
        session, refresh_token, settings
    )
    _set_refresh_cookie(response, new_refresh_token, settings)
    return TokenResponse(access_token=auth_service.create_user_access_token(user, settings))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response, session: SessionDep, refresh_token: RefreshCookie = None
) -> None:
    await auth_service.revoke_refresh_token(session, refresh_token)
    _clear_refresh_cookie(response)


@router.get("/google")
async def google_login() -> None:
    raise NotImplementedYetError()


@router.get("/google/callback")
async def google_callback() -> None:
    raise NotImplementedYetError()
