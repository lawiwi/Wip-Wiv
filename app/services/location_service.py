"""Administración de ubicaciones (negocios o puntos de venta)."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.security import Location
from app.infrastructure.database import session_scope
from app.repositories import security_repository as repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.session import SessionContext
from app.services.validation import clean_name, normalize_location_code


@dataclass(frozen=True)
class LocationInfo:
    id: str
    code: str
    name: str
    is_active: bool


def _to_info(location: Location) -> LocationInfo:
    return LocationInfo(location.id, location.code, location.name, location.is_active)


class LocationService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def list_active_for_login(self) -> list[LocationInfo]:
        """Sin autenticación: se necesita para elegir la ubicación al iniciar sesión."""
        with session_scope(self._factory) as session:
            return [_to_info(loc) for loc in repo.list_locations(session, only_active=True)]

    def list_all(self, ctx: SessionContext) -> list[LocationInfo]:
        ctx.require("settings.manage")
        with session_scope(self._factory) as session:
            return [_to_info(loc) for loc in repo.list_locations(session)]

    def create(self, ctx: SessionContext, code: str, name: str) -> str:
        ctx.require("settings.manage")
        code = normalize_location_code(code)
        name = clean_name(name, "El nombre de la ubicación")
        with session_scope(self._factory) as session:
            if repo.get_location_by_code(session, code) is not None:
                raise ValidationError("Ya existe una ubicación con ese código.")
            if any(loc.name.casefold() == name.casefold() for loc in repo.list_locations(session)):
                raise ValidationError("Ya existe una ubicación con ese nombre.")
            location = Location(code=code, name=name, created_by=ctx.user_id)
            session.add(location)
            session.flush()
            record_event(
                session,
                "locations.created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="location",
                entity_id=location.id,
                details={"code": code, "name": name},
            )
            return location.id

    def set_active(self, ctx: SessionContext, location_id: str, active: bool) -> None:
        ctx.require("settings.manage")
        with session_scope(self._factory) as session:
            location = repo.get_location(session, location_id)
            if location is None:
                raise NotFoundError("La ubicación no existe.")
            if not active and location.is_active and repo.count_active_locations(session) <= 1:
                raise ValidationError("Debe quedar al menos una ubicación activa.")
            location.is_active = active
            record_event(
                session,
                "locations.activated" if active else "locations.deactivated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="location",
                entity_id=location.id,
            )
