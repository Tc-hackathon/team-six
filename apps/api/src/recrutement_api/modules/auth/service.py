"""Logique métier d'authentification (argon2id, JWT, rotation refresh, mode démo)."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlmodel import Session, col, select

from recrutement_api.core.config import Settings
from recrutement_api.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    password_needs_rehash,
    verify_dummy_password,
    verify_password,
)
from recrutement_api.modules.auth.demo_personas import (
    DEMO_PERSONAS,
    DEMO_PERSONAS_BY_EMAIL,
    DemoPersonaKey,
)
from recrutement_api.modules.auth.models import RefreshToken, User, UserRole, utcnow
from recrutement_api.modules.auth.schemas import (
    AuthenticatedUser,
    DemoPersonaRead,
    UserRead,
    UserSummary,
)


class AuthError(Exception):
    def __init__(self, message: str, *, code: str, status_code: int) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


class InvalidCredentialsError(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "Identifiants invalides.",
            code="INVALID_CREDENTIALS",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class InvalidRefreshTokenError(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "Session expirée ou invalide.",
            code="INVALID_REFRESH_TOKEN",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


class DemoModeDisabledError(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "Le mode démo est désactivé sur cet environnement.",
            code="DEMO_MODE_DISABLED",
            status_code=status.HTTP_403_FORBIDDEN,
        )


class DemoPersonaNotFoundError(AuthError):
    def __init__(self, message: str = "Persona de démo introuvable.") -> None:
        super().__init__(
            message,
            code="DEMO_PERSONA_NOT_FOUND",
            status_code=status.HTTP_404_NOT_FOUND,
        )


def _require_user_id(user_id: int | None) -> int:
    if user_id is None:
        raise RuntimeError("Identifiant utilisateur manquant après persistance.")
    return user_id


def normalize_email(email: str) -> str:
    return email.strip().lower()


def to_authenticated_user(user: User) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=_require_user_id(user.id),
        email=user.email,
        nom=user.nom,
        prenom=user.prenom,
        role=UserRole(user.role),
        department_id=user.department_id,
        actif=user.actif,
    )


def to_user_read(user: User) -> UserRead:
    return UserRead(
        id=_require_user_id(user.id),
        email=user.email,
        nom=user.nom,
        prenom=user.prenom,
        role=UserRole(user.role),
        department_id=user.department_id,
        actif=user.actif,
        created_at=user.created_at,
    )


def to_user_summary(user: User) -> UserSummary:
    return UserSummary(
        id=_require_user_id(user.id),
        email=user.email,
        nom=user.nom,
        prenom=user.prenom,
        role=UserRole(user.role),
        department_id=user.department_id,
    )


def get_active_user(session: Session, user_id: int) -> User | None:
    user = session.get(User, user_id)
    if user is None or not user.actif:
        return None
    return user


def list_active_users_by_ids(
    session: Session,
    user_ids: Sequence[int],
    *,
    roles: Sequence[UserRole] | None = None,
) -> list[UserSummary]:
    """Service public utilisé par `organisation` pour éviter tout import de `auth.models`."""
    if not user_ids:
        return []
    stmt = select(User).where(col(User.id).in_(list(user_ids)), col(User.actif).is_(True))
    if roles:
        stmt = stmt.where(col(User.role).in_([role.value for role in roles]))
    stmt = stmt.order_by(col(User.nom), col(User.prenom), col(User.id))
    return [to_user_summary(user) for user in session.exec(stmt).all()]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def authenticate_user(session: Session, email: str, password: str) -> User:
    normalized = normalize_email(email)
    user = session.exec(select(User).where(User.email == normalized)).first()
    if user is None:
        verify_dummy_password(password)
        raise InvalidCredentialsError()

    if not verify_password(password, user.password_hash):
        raise InvalidCredentialsError()

    if not user.actif:
        raise InvalidCredentialsError()

    # Mise à niveau transparente du hachage si les paramètres argon2id évoluent.
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        session.add(user)
        session.commit()
        session.refresh(user)

    return user


def _persist_refresh_token(
    session: Session,
    *,
    user_id: int,
    settings: Settings,
    now: datetime,
) -> tuple[str, datetime]:
    raw_token, token_hash = generate_refresh_token()
    expires_at = now + timedelta(days=settings.jwt_refresh_token_expire_days)
    session.add(
        RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            created_at=now,
        )
    )
    return raw_token, expires_at


def issue_session_tokens(
    session: Session,
    user: User,
    settings: Settings,
) -> tuple[str, str, int]:
    """Émet un JWT d'accès (15 min) + un refresh token (7j) persisté haché en SHA-256."""
    now = utcnow()
    user_id = _require_user_id(user.id)
    access_token, _ = create_access_token(
        user_id=user_id,
        role=user.role,
        settings=settings,
        now=now,
    )
    raw_refresh_token, _ = _persist_refresh_token(
        session,
        user_id=user_id,
        settings=settings,
        now=now,
    )
    session.commit()
    return access_token, raw_refresh_token, settings.jwt_access_token_expire_minutes * 60


def _revoke_all_user_tokens(session: Session, user_id: int, revoked_at: datetime) -> None:
    active_tokens = session.exec(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id,
            col(RefreshToken.revoked_at).is_(None),
        )
    ).all()
    for token in active_tokens:
        token.revoked_at = revoked_at
        session.add(token)


def rotate_refresh_token(
    session: Session,
    raw_refresh_token: str | None,
    settings: Settings,
) -> tuple[User, str, str, int]:
    """Effectue la rotation du refresh token ; révoque tout en cas de réutilisation."""
    if not raw_refresh_token:
        raise InvalidRefreshTokenError()

    token_hash = hash_refresh_token(raw_refresh_token)
    now = utcnow()

    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    stored = session.exec(stmt).first()
    if stored is None:
        raise InvalidRefreshTokenError()

    if stored.revoked_at is not None:
        # Réutilisation d'un refresh token déjà révoqué : compromission potentielle.
        _revoke_all_user_tokens(session, stored.user_id, now)
        session.commit()
        raise InvalidRefreshTokenError()

    if _ensure_utc(stored.expires_at) <= now:
        stored.revoked_at = now
        session.add(stored)
        session.commit()
        raise InvalidRefreshTokenError()

    user = get_active_user(session, stored.user_id)
    if user is None:
        stored.revoked_at = now
        session.add(stored)
        session.commit()
        raise InvalidRefreshTokenError()

    stored.revoked_at = now
    session.add(stored)

    user_id = _require_user_id(user.id)
    access_token, _ = create_access_token(
        user_id=user_id,
        role=user.role,
        settings=settings,
        now=now,
    )
    new_raw_refresh, _ = _persist_refresh_token(
        session,
        user_id=user_id,
        settings=settings,
        now=now,
    )
    session.commit()
    return user, access_token, new_raw_refresh, settings.jwt_access_token_expire_minutes * 60


def revoke_refresh_token(session: Session, raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    token_hash = hash_refresh_token(raw_refresh_token)
    stored = session.exec(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    ).first()
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = utcnow()
        session.add(stored)
        session.commit()


def list_demo_personas(settings: Settings) -> list[DemoPersonaRead]:
    if not settings.demo_mode:
        raise DemoModeDisabledError()
    return [
        DemoPersonaRead(
            key=spec.key,
            email=spec.email,
            role=spec.role,
            label=spec.label,
        )
        for spec in DEMO_PERSONAS.values()
    ]


def authenticate_demo_persona(
    session: Session,
    *,
    persona: DemoPersonaKey | None,
    email: str | None,
    settings: Settings,
) -> User:
    if not settings.demo_mode:
        raise DemoModeDisabledError()

    if persona is not None:
        spec = DEMO_PERSONAS.get(persona)
    elif email is not None:
        spec = DEMO_PERSONAS_BY_EMAIL.get(normalize_email(email))
    else:
        spec = None

    if spec is None:
        raise DemoPersonaNotFoundError()

    user = session.exec(select(User).where(User.email == spec.email)).first()
    if user is None or not user.actif or user.role != spec.role.value:
        raise DemoPersonaNotFoundError(
            "Le compte de démo demandé n'est pas initialisé ou ne correspond pas au rôle attendu."
        )
    return user
