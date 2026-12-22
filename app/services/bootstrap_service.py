"""Preparación inicial: catálogo de permisos, roles base y primer uso del sistema."""

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.permissions import DEFAULT_ROLES, OWNER_ROLE, PERMISSIONS
from app.domain.security import Location, Permission, Role, User
from app.infrastructure.database import session_scope
from app.infrastructure.security import hash_password
from app.repositories import security_repository as repo
from app.services.audit_service import record_event
from app.services.errors import ServiceError, ValidationError
from app.services.validation import (
    clean_name,
    normalize_location_code,
    normalize_username,
    validate_password,
)


def sync_permissions_and_roles(session: Session) -> None:
    """Crea los permisos y roles que falten.

    - Propietario: siempre queda con todos los permisos.
    - Otros roles del sistema: solo reciben los permisos NUEVOS que les corresponden,
      sin devolver los que alguien les haya quitado a propósito.
    """
    existing = {p.code: p for p in session.scalars(select(Permission))}
    new_codes: set[str] = set()
    for code, (module, description) in PERMISSIONS.items():
        if code not in existing:
            permission = Permission(code=code, module=module, description=description)
            session.add(permission)
            existing[code] = permission
            new_codes.add(code)

    for code, (name, description, permission_codes) in DEFAULT_ROLES.items():
        role = repo.get_role_by_code(session, code)
        if role is None:
            role = Role(code=code, name=name, description=description, is_system=True)
            role.permissions = [existing[c] for c in sorted(permission_codes)]
            session.add(role)
            continue

        have = {p.code for p in role.permissions}
        if code == OWNER_ROLE:
            wanted = set(PERMISSIONS) - have
        else:
            wanted = (new_codes & permission_codes) - have
        role.permissions.extend(existing[c] for c in sorted(wanted))
    session.flush()


class BootstrapService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def sync_catalog(self) -> None:
        with session_scope(self._factory) as session:
            sync_permissions_and_roles(session)

    def is_first_run(self) -> bool:
        with session_scope(self._factory) as session:
            return repo.count_users(session) == 0

    def first_run_setup(
        self,
        *,
        owner_full_name: str,
        owner_username: str,
        owner_password: str,
        locations: list[tuple[str, str]],
    ) -> None:
        username = normalize_username(owner_username)
        full_name = clean_name(owner_full_name, "El nombre completo")
        validate_password(owner_password, username)
        if not locations:
            raise ValidationError("Debes crear al menos una ubicación.")
        cleaned = [
            (normalize_location_code(code), clean_name(name, "El nombre de la ubicación"))
            for code, name in locations
        ]
        if len({code for code, _ in cleaned}) != len(cleaned):
            raise ValidationError("Los códigos de ubicación deben ser distintos.")
        if len({name.casefold() for _, name in cleaned}) != len(cleaned):
            raise ValidationError("Los nombres de ubicación deben ser distintos.")

        with session_scope(self._factory) as session:
            if repo.count_users(session) > 0:
                raise ServiceError("El sistema ya fue configurado.")
            sync_permissions_and_roles(session)
            owner_role = repo.get_role_by_code(session, OWNER_ROLE)

            created = [Location(code=code, name=name) for code, name in cleaned]
            session.add_all(created)
            session.flush()

            owner = User(
                username=username,
                full_name=full_name,
                password_hash=hash_password(owner_password),
                default_location_id=created[0].id,
            )
            owner.roles = [owner_role]
            session.add(owner)
            session.flush()
            record_event(
                session,
                "system.first_run",
                user_id=owner.id,
                entity_type="user",
                entity_id=owner.id,
                details={"locations": [code for code, _ in cleaned]},
            )
