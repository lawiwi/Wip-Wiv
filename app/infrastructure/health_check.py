"""Tabla y función de diagnóstico: comprueba que la base crea y lee registros."""

from sqlalchemy import String, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import (
    Base,
    UUIDPrimaryKeyMixin,
    create_session_factory,
    session_scope,
)
from app.infrastructure.utils import utc_now_iso


class HealthCheck(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "health_check"

    message: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[str] = mapped_column(String(32), default=utc_now_iso)


def run_database_check(engine: Engine) -> str:
    factory = create_session_factory(engine)
    with session_scope(factory) as session:
        record = HealthCheck(message="Conexión a SQLite correcta")
        session.add(record)
        session.flush()
        record_id = record.id

    with session_scope(factory) as session:
        saved = session.get(HealthCheck, record_id)
        total = session.scalar(select(func.count()).select_from(HealthCheck))
        return f"OK: registro {saved.id[:8]} guardado y leído ({total} en total)"
