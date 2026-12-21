"""Registro y consulta de eventos de auditoría."""

import json
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.security import AuditEvent
from app.infrastructure.database import session_scope
from app.repositories import security_repository as repo
from app.services.session import SessionContext


def record_event(
    session: Session,
    action: str,
    *,
    user_id: str | None = None,
    location_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    details: dict | None = None,
) -> AuditEvent:
    """Añade un evento a la MISMA transacción de la operación que lo origina."""
    event = AuditEvent(
        action=action,
        user_id=user_id,
        location_id=location_id,
        entity_type=entity_type,
        entity_id=entity_id,
        details=json.dumps(details, ensure_ascii=False) if details else None,
    )
    session.add(event)
    return event


@dataclass(frozen=True)
class AuditInfo:
    occurred_at: str
    username: str | None
    action: str
    entity_type: str | None
    details: str | None


class AuditService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def list_recent(self, ctx: SessionContext, limit: int = 200) -> list[AuditInfo]:
        ctx.require("audit.view")
        with session_scope(self._factory) as session:
            return [
                AuditInfo(e.occurred_at, username, e.action, e.entity_type, e.details)
                for e, username in repo.list_audit_events(session, limit)
            ]
