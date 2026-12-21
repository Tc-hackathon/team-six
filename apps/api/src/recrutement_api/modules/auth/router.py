"""Routes HTTP du module auth (login JWT, refresh par cookie, logout, me, mode démo)."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status

from recrutement_api.core.config import Settings, get_settings
from recrutement_api.core.db import SessionDep
from recrutement_api.modules.auth import service
from recrutement_api.modules.auth.dependencies import CurrentUserDep
from recrutement_api.modules.auth.schemas import (
    DemoLoginRequest,
    DemoPersonaRead,
    LoginRequest,
    TokenResponse,
    UserRead,
)

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"

router = APIRouter(prefix="/auth", tags=["auth"])
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _set_refresh_cookie(response: Response, raw_token: str, settings: Settings) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.jwt_refresh_token_expire_days * 86400,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


def _raise_http(exc: service.AuthError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"error": exc.message, "code": exc.code},
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Connexion par email et mot de passe (argon2id → JWT 15 min + refresh cookie 7j)",
)
def login(
    payload: LoginRequest,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
    try:
        user = service.authenticate_user(session, payload.email, payload.password)
    except service.AuthError as exc:
        raise _raise_http(exc) from exc

    access_token, raw_refresh, expires_in = service.issue_session_tokens(session, user, settings)
    _set_refresh_cookie(response, raw_refresh, settings)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=service.to_user_read(user),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Renouvelle le JWT d'accès avec rotation du refresh token en cookie HttpOnly",
)
def refresh(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> TokenResponse:
    try:
        user, access_token, new_raw_refresh, expires_in = service.rotate_refresh_token(
            session, refresh_token, settings
        )
    except service.AuthError as exc:
        _clear_refresh_cookie(response, settings)
        raise _raise_http(exc) from exc

    _set_refresh_cookie(response, new_raw_refresh, settings)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=service.to_user_read(user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Révoque le refresh token courant et efface le cookie",
)
def logout(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)] = None,
) -> None:
    service.revoke_refresh_token(session, refresh_token)
    _clear_refresh_cookie(response, settings)


@router.get(
    "/me",
    response_model=UserRead,
    summary="Identité de l'utilisateur authentifié",
)
def read_me(current_user: CurrentUserDep, session: SessionDep) -> UserRead:
    user = service.get_active_user(session, current_user.id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session invalide.",
        )
    return service.to_user_read(user)


@router.get(
    "/demo-personas",
    response_model=list[DemoPersonaRead],
    summary="Liste les 6 personas de l'Annexe (uniquement si DEMO_MODE=true)",
)
def get_demo_personas(settings: SettingsDep) -> list[DemoPersonaRead]:
    try:
        return service.list_demo_personas(settings)
    except service.AuthError as exc:
        raise _raise_http(exc) from exc


@router.post(
    "/demo-login",
    response_model=TokenResponse,
    summary="Connexion rapide à un persona de démo via vrai JWT (uniquement si DEMO_MODE=true)",
)
def demo_login(
    payload: DemoLoginRequest,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
    try:
        user = service.authenticate_demo_persona(
            session,
            persona=payload.persona,
            email=payload.email,
            settings=settings,
        )
    except service.AuthError as exc:
        raise _raise_http(exc) from exc

    access_token, raw_refresh, expires_in = service.issue_session_tokens(session, user, settings)
    _set_refresh_cookie(response, raw_refresh, settings)
    return TokenResponse(
        access_token=access_token,
        expires_in=expires_in,
        user=service.to_user_read(user),
    )
