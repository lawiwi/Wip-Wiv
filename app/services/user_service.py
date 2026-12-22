"""Administración de usuarios, roles y configuración de turnos."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.permissions import OWNER_ROLE
from app.domain.security import User
from app.infrastructure.database import session_scope
from app.infrastructure.security import hash_password
from app.repositories import security_repository as repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.session import SessionContext
from app.services.validation import (
    clean_name,
    normalize_shift_time,
    normalize_username,
    validate_password,
)


@dataclass(frozen=True)
class UserInfo:
    id: str
    username: str
    full_name: str
    is_active: bool
    role_names: tuple[str, ...]
    tracks_shifts: bool
    shift_start_time: str | None


@dataclass(frozen=True)
class RoleInfo:
    code: str
    name: str


def _is_owner(user: User) -> bool:
    return any(role.code == OWNER_ROLE for role in user.roles)


def _check_shift_settings(tracks_shifts: bool, shift_start_time: str | None) -> str | None:
    start_time = normalize_shift_time(shift_start_time)
    if start_time and not tracks_shifts:
        raise ValidationError("Para definir una hora de entrada activa el registro de turnos.")
    return start_time if tracks_shifts else None


class UserService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def list_users(self, ctx: SessionContext) -> list[UserInfo]:
        ctx.require("users.manage")
        with session_scope(self._factory) as session:
            return [
                UserInfo(
                    id=user.id,
                    username=user.username,
                    full_name=user.full_name,
                    is_active=user.is_active,
                    role_names=tuple(role.name for role in user.roles),
                    tracks_shifts=user.tracks_shifts,
                    shift_start_time=user.shift_start_time,
                )
                for user in repo.list_users(session)
            ]

    def list_assignable_roles(self, ctx: SessionContext) -> list[RoleInfo]:
        ctx.require("users.manage")
        with session_scope(self._factory) as session:
            return [
                RoleInfo(role.code, role.name)
                for role in repo.list_roles(session)
                if role.is_active and (role.code != OWNER_ROLE or ctx.has("roles.manage"))
            ]

    def create_user(
        self,
        ctx: SessionContext,
        *,
        username: str,
        full_name: str,
        password: str,
        role_codes: list[str],
        default_location_id: str | None = None,
        tracks_shifts: bool = False,
        shift_start_time: str | None = None,
    ) -> str:
        """Crea un usuario con la contraseña fija que asigna quien lo crea."""
        ctx.require("users.manage")
        username = normalize_username(username)
        full_name = clean_name(full_name, "El nombre completo")
        validate_password(password, username)
        start_time = _check_shift_settings(tracks_shifts, shift_start_time)
        if not role_codes:
            raise ValidationError("Selecciona al menos un rol.")

        with session_scope(self._factory) as session:
            if repo.get_user_by_username(session, username) is not None:
                raise ValidationError("Ya existe un usuario con ese nombre de usuario.")

            roles = []
            for code in role_codes:
                role = repo.get_role_by_code(session, code)
                if role is None or not role.is_active:
                    raise NotFoundError(f"El rol '{code}' no existe.")
                if code == OWNER_ROLE:
                    ctx.require("roles.manage")
                roles.append(role)

            user = User(
                username=username,
                full_name=full_name,
                password_hash=hash_password(password),
                must_change_password=False,
                default_location_id=default_location_id,
                tracks_shifts=tracks_shifts,
                shift_start_time=start_time,
                created_by=ctx.user_id,
            )
            user.roles = roles
            session.add(user)
            session.flush()
            record_event(
                session,
                "users.created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="user",
                entity_id=user.id,
                details={"username": username, "roles": list(role_codes)},
            )
            return user.id

    def set_active(self, ctx: SessionContext, user_id: str, active: bool) -> None:
        ctx.require("users.manage")
        with session_scope(self._factory) as session:
            user = self._get_user(session, user_id)
            if _is_owner(user):
                ctx.require("roles.manage")
            if not active:
                if user.id == ctx.user_id:
                    raise ValidationError("No puedes desactivar tu propio usuario.")
                if user.is_active and _is_owner(user) and repo.count_active_owners(session) <= 1:
                    raise ValidationError("Debe quedar al menos un propietario activo.")
            user.is_active = active
            record_event(
                session,
                "users.activated" if active else "users.deactivated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="user",
                entity_id=user.id,
            )

    def reset_password(self, ctx: SessionContext, user_id: str, new_password: str) -> None:
        """Asigna una nueva contraseña fija (también desbloquea la cuenta)."""
        ctx.require("users.manage")
        with session_scope(self._factory) as session:
            user = self._get_user(session, user_id)
            if _is_owner(user):
                ctx.require("roles.manage")
            validate_password(new_password, user.username)
            user.password_hash = hash_password(new_password)
            user.must_change_password = False
            user.failed_login_attempts = 0
            user.locked_until = None
            record_event(
                session,
                "users.password_reset",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="user",
                entity_id=user.id,
            )

    def update_shift_settings(
        self,
        ctx: SessionContext,
        user_id: str,
        tracks_shifts: bool,
        shift_start_time: str | None,
    ) -> None:
        ctx.require("users.manage")
        start_time = _check_shift_settings(tracks_shifts, shift_start_time)
        with session_scope(self._factory) as session:
            user = self._get_user(session, user_id)
            if _is_owner(user):
                ctx.require("roles.manage")
            user.tracks_shifts = tracks_shifts
            user.shift_start_time = start_time
            record_event(
                session,
                "users.shift_settings_changed",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="user",
                entity_id=user.id,
                details={"tracks_shifts": tracks_shifts, "shift_start_time": start_time},
            )

    @staticmethod
    def _get_user(session: Session, user_id: str) -> User:
        user = repo.get_user(session, user_id)
        if user is None:
            raise NotFoundError("El usuario no existe.")
        return user
