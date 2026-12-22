"""Modelo de turnos de trabajo."""

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.database import Base, UUIDPrimaryKeyMixin
from app.infrastructure.utils import utc_now_iso


class WorkShift(UUIDPrimaryKeyMixin, Base):
    """Un turno: desde que el usuario ingresa hasta que sale (todo en UTC)."""

    __tablename__ = "work_shifts"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), index=True)
    location_id: Mapped[str] = mapped_column(String(36), ForeignKey("locations.id"))
    started_at: Mapped[str] = mapped_column(String(32), default=utc_now_iso, index=True)
    last_seen_at: Mapped[str] = mapped_column(String(32), default=utc_now_iso)
    ended_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    end_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    scheduled_start: Mapped[str | None] = mapped_column(String(32), nullable=True)
    late_minutes: Mapped[int] = mapped_column(Integer, default=0)
