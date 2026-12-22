"""Inicio y cierre de sesión, bloqueo por intentos fallidos y cambio de contraseña."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.database import session_scope
from app.infrastructure.security import hash_password, needs_rehash, verify_password
from app.infrastructure.utils import utc_now, utc_now_iso
from app.repositories import security_repository as repo
from app.services.audit_service import record_event
from app.services.errors import (
    AccountLockedError,
    AuthenticationError,
    ServiceError,
    ValidationError,
)
from app.services.session import SessionContext
from app.services.shift_service import END_LOGOUT, end_shift, start_shift
from app.services.validation import validate_password

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 5
GENERIC_LOGIN_ERROR = "Usuario o contraseña incorrectos."


def _is_locked(locked_until: str | None, now: datetime) -> bool:
    return bool(locked_until) and datetime.fromisoformat(locked_until) > now


class AuthService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def login(self, username: str, password: str, location_id: str) -> SessionContext:
        normalized = (username or "").strip().lower()
        failure: ServiceError | None = None
        context: SessionContext | None = None

        # Los fallos se registran y se confirman ANTES de lanzar el error,
        # para que el contador y la auditoría no se pierdan en un rollback.
        with session_scope(self._factory) as session:
            now = utc_now()
            user = repo.get_user_by_username(session, normalized)
            location = repo.get_location(session, location_id) if location_id else None

            if user is None or not user.is_active:
                record_event(
                    session,
                    "auth.login_failed",
                    details={"username": normalized, "reason": "usuario_inexistente_o_inactivo"},
                )
                failure = AuthenticationError(GENERIC_LOGIN_ERROR)
            elif _is_locked(user.locked_until, now):
                record_event(session, "auth.login_blocked", user_id=user.id)
                failure = AccountLockedError(
                    f"Cuenta bloqueada temporalmente. Intenta de nuevo en {LOCK_MINUTES} minutos."
                )
            elif not verify_password(user.password_hash, password or ""):
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= MAX_FAILED_ATTEMPTS:
                    user.failed_login_attempts = 0
                    user.locked_until = (now + timedelta(minutes=LOCK_MINUTES)).isoformat(
                        timespec="milliseconds"
                    )
                    record_event(session, "auth.account_locked", user_id=user.id)
                record_event(
                    session,
                    "auth.login_failed",
                    user_id=user.id,
                    details={"reason": "contrasena_incorrecta"},
                )
                failure = AuthenticationError(GENERIC_LOGIN_ERROR)
            elif location is None or not location.is_active:
                failure = ValidationError("Selecciona una ubicación válida.")
            else:
                user.failed_login_attempts = 0
                user.locked_until = None
                user.last_login_at = utc_now_iso()
                if needs_rehash(user.password_hash):
                    user.password_hash = hash_password(password)
                active_roles = [role for role in user.roles if role.is_active]
                permissions = frozenset(
                    permission.code for role in active_roles for permission in role.permissions
                )
                shift = start_shift(session, user, location.id, now)
                context = SessionContext(
                    user_id=user.id,
                    username=user.username,
                    full_name=user.full_name,
                    location_id=location.id,
                    location_name=location.name,
                    permissions=permissions,
                    must_change_password=user.must_change_password,
                    shift_id=shift.id if shift is not None else None,
                )
                record_event(
                    session, "auth.login_success", user_id=user.id, location_id=location.id
                )

        if failure is not None:
            raise failure
        assert context is not None
        return context

    def logout(self, ctx: SessionContext, reason: str = END_LOGOUT) -> None:
        """Cierra la sesión y, si el usuario registra turnos, termina su turno."""
        with session_scope(self._factory) as session:
            if ctx.shift_id is not None:
                end_shift(session, ctx.shift_id, utc_now(), reason)
            record_event(
                session,
                "auth.logout",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                details={"reason": reason},
            )

    def change_own_password(
        self, ctx: SessionContext, current_password: str, new_password: str
    ) -> None:
        ctx.require("account.change_password")
        with session_scope(self._factory) as session:
            user = repo.get_user(session, ctx.user_id)
            if user is None or not verify_password(user.password_hash, current_password or ""):
                raise AuthenticationError("La contraseña actual no es correcta.")
            validate_password(new_password, user.username)
            if verify_password(user.password_hash, new_password):
                raise ValidationError("La nueva contraseña debe ser distinta de la actual.")
            user.password_hash = hash_password(new_password)
            user.must_change_password = False
            record_event(
                session,
                "users.password_changed",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="user",
                entity_id=user.id,
            )
