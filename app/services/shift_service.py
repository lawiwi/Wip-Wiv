"""Turnos de trabajo: se abren al ingresar, se cierran al salir y los consulta el propietario."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.security import Location, User
from app.domain.shifts import WorkShift
from app.infrastructure.database import session_scope
from app.infrastructure.utils import LOCAL_TZ, to_local, utc_now, utc_now_iso
from app.services.audit_service import record_event
from app.services.errors import ValidationError
from app.services.session import SessionContext

LATE_TOLERANCE_MINUTES = 10

END_LOGOUT = "logout"
END_APP_CLOSED = "app_closed"
END_AUTO = "auto_closed"


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat(timespec="milliseconds")


def compute_late_minutes(now_utc: datetime, shift_start_time: str | None) -> tuple[str | None, int]:
    """Devuelve (hora de entrada esperada en UTC ISO, minutos de retraso).

    Solo hay retraso si se supera la tolerancia; antes o dentro de ella es 0.
    """
    if not shift_start_time:
        return None, 0
    hour, minute = (int(part) for part in shift_start_time.split(":"))
    local_now = to_local(now_utc)
    scheduled_local = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    minutes_after = int((local_now - scheduled_local).total_seconds() // 60)
    late = minutes_after if minutes_after > LATE_TOLERANCE_MINUTES else 0
    return _iso(scheduled_local), late


def start_shift(session: Session, user: User, location_id: str, now: datetime) -> WorkShift | None:
    """Cierra turnos que quedaron abiertos y abre uno nuevo si el usuario registra turnos."""
    stale = session.scalars(
        select(WorkShift).where(WorkShift.user_id == user.id, WorkShift.ended_at.is_(None))
    ).all()
    for shift in stale:
        shift.ended_at = shift.last_seen_at
        shift.end_reason = END_AUTO
        record_event(
            session,
            "shifts.auto_closed",
            user_id=user.id,
            location_id=shift.location_id,
            entity_type="work_shift",
            entity_id=shift.id,
        )

    if not user.tracks_shifts:
        return None

    local_midnight = datetime.combine(to_local(now).date(), time.min, tzinfo=LOCAL_TZ)
    already_today = session.scalar(
        select(func.count())
        .select_from(WorkShift)
        .where(WorkShift.user_id == user.id, WorkShift.started_at >= _iso(local_midnight))
    )
    scheduled, late = compute_late_minutes(now, user.shift_start_time)
    if already_today:
        late = 0  # solo el primer ingreso del día cuenta como llegada tarde

    shift = WorkShift(
        user_id=user.id,
        location_id=location_id,
        started_at=_iso(now),
        last_seen_at=_iso(now),
        scheduled_start=scheduled,
        late_minutes=late,
    )
    session.add(shift)
    session.flush()
    record_event(
        session,
        "shifts.started",
        user_id=user.id,
        location_id=location_id,
        entity_type="work_shift",
        entity_id=shift.id,
        details={"late_minutes": late},
    )
    return shift


def end_shift(session: Session, shift_id: str, now: datetime, reason: str) -> None:
    shift = session.get(WorkShift, shift_id)
    if shift is None or shift.ended_at is not None:
        return
    shift.ended_at = _iso(now)
    shift.last_seen_at = _iso(now)
    shift.end_reason = reason
    record_event(
        session,
        "shifts.ended",
        user_id=shift.user_id,
        location_id=shift.location_id,
        entity_type="work_shift",
        entity_id=shift.id,
        details={"reason": reason},
    )


@dataclass(frozen=True)
class ShiftInfo:
    """Turno para mostrar. Las fechas están en hora local de Colombia."""

    id: str
    username: str
    full_name: str
    location_name: str
    started_at: datetime
    ended_at: datetime | None
    duration_minutes: int
    late_minutes: int
    end_reason: str | None

    @property
    def is_open(self) -> bool:
        return self.ended_at is None


@dataclass(frozen=True)
class UserShiftSummary:
    username: str
    full_name: str
    shifts_count: int
    total_minutes: int
    late_count: int
    total_late_minutes: int


def summarize_by_user(shifts: list[ShiftInfo]) -> list[UserShiftSummary]:
    grouped: dict[str, list[ShiftInfo]] = {}
    for shift in shifts:
        grouped.setdefault(shift.username, []).append(shift)

    summaries = []
    for username, items in grouped.items():
        late = [s for s in items if s.late_minutes > 0]
        summaries.append(
            UserShiftSummary(
                username=username,
                full_name=items[0].full_name,
                shifts_count=len(items),
                total_minutes=sum(s.duration_minutes for s in items),
                late_count=len(late),
                total_late_minutes=sum(s.late_minutes for s in late),
            )
        )
    return sorted(summaries, key=lambda s: s.full_name)


class ShiftService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def heartbeat(self, ctx: SessionContext) -> None:
        """Marca actividad del turno; sirve para cerrar bien un turno si el programa se cae."""
        if ctx.shift_id is None:
            return
        with session_scope(self._factory) as session:
            shift = session.get(WorkShift, ctx.shift_id)
            if shift is not None and shift.ended_at is None:
                shift.last_seen_at = utc_now_iso()

    def list_shifts(self, ctx: SessionContext, date_from: date, date_to: date) -> list[ShiftInfo]:
        ctx.require("shifts.view")
        if date_to < date_from:
            raise ValidationError("La fecha final no puede ser anterior a la inicial.")

        start = datetime.combine(date_from, time.min, tzinfo=LOCAL_TZ)
        end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=LOCAL_TZ)
        now = utc_now()

        statement = (
            select(WorkShift, User.username, User.full_name, Location.name)
            .join(User, WorkShift.user_id == User.id)
            .join(Location, WorkShift.location_id == Location.id)
            .where(WorkShift.started_at >= _iso(start), WorkShift.started_at < _iso(end))
            .order_by(WorkShift.started_at.desc())
        )
        result: list[ShiftInfo] = []
        with session_scope(self._factory) as session:
            for shift, username, full_name, location_name in session.execute(statement):
                started = datetime.fromisoformat(shift.started_at)
                ended = datetime.fromisoformat(shift.ended_at) if shift.ended_at else None
                duration = max(0, int(((ended or now) - started).total_seconds() // 60))
                result.append(
                    ShiftInfo(
                        id=shift.id,
                        username=username,
                        full_name=full_name,
                        location_name=location_name,
                        started_at=to_local(started),
                        ended_at=to_local(ended) if ended else None,
                        duration_minutes=duration,
                        late_minutes=shift.late_minutes,
                        end_reason=shift.end_reason,
                    )
                )
        return result
