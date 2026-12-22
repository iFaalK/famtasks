"""Public auth endpoints. The refresh token travels in an httpOnly cookie."""

import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Cookie, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, SettingsDep
from app.db import SessionDep
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.security import new_token
from app.services import auth as auth_service
from app.services import google

logger = logging.getLogger(__name__)

PREFIX = "/api/users/auth"
REFRESH_COOKIE = "refresh_token"
# state and PKCE verifier of a Google sign-in in progress, "<state>.<verifier>".
GOOGLE_COOKIE = "google_oauth"
GOOGLE_COOKIE_PATH = f"{PREFIX}/google"

router = APIRouter(prefix=PREFIX, tags=["auth"])

RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]
GoogleCookie = Annotated[str | None, Cookie(alias=GOOGLE_COOKIE)]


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


def _to_frontend(settings: Settings, path: str) -> RedirectResponse:
    return RedirectResponse(f"{settings.public_base_url}{path}", status_code=status.HTTP_302_FOUND)


def _sign_in_failed(settings: Settings) -> RedirectResponse:
    return _to_frontend(settings, "/login?error=google")


@router.get("/google")
async def google_login(settings: SettingsDep) -> RedirectResponse:
    if not settings.google_client_id:
        return _sign_in_failed(settings)
    state, verifier = new_token(), new_token()
    response = RedirectResponse(
        google.authorization_url(settings, state, verifier), status_code=status.HTTP_302_FOUND
    )
    # samesite=lax still sends it on the top-level redirect back from Google.
    response.set_cookie(
        GOOGLE_COOKIE,
        f"{state}.{verifier}",
        max_age=600,
        path=GOOGLE_COOKIE_PATH,
        httponly=True,
        secure=settings.public_base_url.startswith("https://"),
        samesite="lax",
    )
    return response


@router.get("/google/callback")
async def google_callback(
    session: SessionDep,
    settings: SettingsDep,
    code: str | None = None,
    state: str | None = None,
    google_oauth: GoogleCookie = None,
) -> RedirectResponse:
    response = await _finish_google_sign_in(session, settings, code, state, google_oauth)
    response.delete_cookie(GOOGLE_COOKIE, path=GOOGLE_COOKIE_PATH)
    return response


async def _finish_google_sign_in(
    session: AsyncSession,
    settings: Settings,
    code: str | None,
    state: str | None,
    cookie: str | None,
) -> RedirectResponse:
    expected_state, _, verifier = (cookie or "").partition(".")
    # Without code (the user cancelled, Google sent ?error=) or with a foreign state: stop.
    if not (code and state and expected_state and hmac.compare_digest(state, expected_state)):
        return _sign_in_failed(settings)
    try:
        identity = await google.fetch_identity(settings, code, verifier)
    except google.GoogleAuthError:
        logger.warning("Google sign-in failed", exc_info=True)
        return _sign_in_failed(settings)

    user = await auth_service.google_user(session, identity)
    refresh_token = await auth_service.issue_refresh_token(session, user, settings)
    response = _to_frontend(settings, "/")  # the frontend gets its access token via /refresh
    _set_refresh_cookie(response, refresh_token, settings)
    return response
