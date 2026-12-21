"""Consultas sobre ubicaciones, usuarios, roles y auditoría. Sin lógica de negocio."""

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.domain.permissions import OWNER_ROLE
from app.domain.security import AuditEvent, Location, Role, User


def count_users(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(User)) or 0


def get_user(session: Session, user_id: str) -> User | None:
    return session.get(User, user_id)


def get_user_by_username(session: Session, username: str) -> User | None:
    return session.scalar(select(User).where(User.username == username))


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.full_name)))


def count_active_owners(session: Session) -> int:
    statement = (
        select(func.count(distinct(User.id)))
        .select_from(User)
        .join(User.roles)
        .where(Role.code == OWNER_ROLE, User.is_active.is_(True))
    )
    return session.scalar(statement) or 0


def get_role_by_code(session: Session, code: str) -> Role | None:
    return session.scalar(select(Role).where(Role.code == code))


def list_roles(session: Session) -> list[Role]:
    return list(session.scalars(select(Role).order_by(Role.name)))


def get_location(session: Session, location_id: str) -> Location | None:
    return session.get(Location, location_id)


def get_location_by_code(session: Session, code: str) -> Location | None:
    return session.scalar(select(Location).where(Location.code == code))


def list_locations(session: Session, only_active: bool = False) -> list[Location]:
    statement = select(Location).order_by(Location.code)
    if only_active:
        statement = statement.where(Location.is_active.is_(True))
    return list(session.scalars(statement))


def count_active_locations(session: Session) -> int:
    statement = select(func.count()).select_from(Location).where(Location.is_active.is_(True))
    return session.scalar(statement) or 0


def list_audit_events(session: Session, limit: int) -> list[tuple[AuditEvent, str | None]]:
    statement = (
        select(AuditEvent, User.username)
        .outerjoin(User, AuditEvent.user_id == User.id)
        .order_by(AuditEvent.occurred_at.desc())
        .limit(limit)
    )
    return [(event, username) for event, username in session.execute(statement)]
