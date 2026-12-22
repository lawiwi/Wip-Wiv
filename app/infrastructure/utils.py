"""Utilidades comunes: UUID, fechas UTC/hora local, texto normalizado y pesos colombianos."""

import secrets
import time
import unicodedata
import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

LOCAL_TZ = ZoneInfo("America/Bogota")


def _uuid7_fallback() -> uuid.UUID:
    """UUIDv7 manual para versiones de Python sin uuid.uuid7 (anteriores a 3.14)."""
    timestamp_ms = time.time_ns() // 1_000_000
    value = (timestamp_ms & 0xFFFFFFFFFFFF) << 80  # 48 bits de tiempo
    value |= 0x7 << 76  # versión 7
    value |= secrets.randbits(12) << 64  # aleatorio A
    value |= 0b10 << 62  # variante RFC 4122
    value |= secrets.randbits(62)  # aleatorio B
    return uuid.UUID(int=value)


def new_uuid() -> str:
    """Nuevo identificador UUIDv7 como texto (así se guarda en SQLite)."""
    generator = getattr(uuid, "uuid7", None)
    return str(generator() if generator else _uuid7_fallback())


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_now_iso() -> str:
    """Fecha y hora actual en UTC, formato ISO 8601 (para auditoría)."""
    return utc_now().isoformat(timespec="milliseconds")


def to_local(value: datetime) -> datetime:
    """Convierte una fecha con zona horaria a la hora de Colombia."""
    if value.tzinfo is None:
        raise ValueError("La fecha debe incluir zona horaria (UTC).")
    return value.astimezone(LOCAL_TZ)


def normalize_text(value: str) -> str:
    """Minúsculas, sin tildes y sin espacios repetidos: base para buscar y evitar duplicados."""
    decomposed = unicodedata.normalize("NFKD", value or "")
    without_marks = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(without_marks.casefold().split())


def format_cop(amount: int) -> str:
    """Formatea un monto entero en pesos colombianos: 1234567 -> '$ 1.234.567'."""
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise TypeError("El dinero debe manejarse como entero COP, nunca como float.")
    sign = "-" if amount < 0 else ""
    return f"{sign}$ {abs(amount):,}".replace(",", ".")
