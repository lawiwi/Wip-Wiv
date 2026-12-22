"""Validaciones y normalización de datos de entrada."""

import re

from app.services.errors import ValidationError

USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,30}$")
LOCATION_CODE_RE = re.compile(r"^[A-Z0-9]{1,5}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MIN_PASSWORD_LENGTH = 8


def clean_name(value: str, field: str, max_length: int = 100) -> str:
    cleaned = " ".join((value or "").split())
    if not cleaned:
        raise ValidationError(f"{field} es obligatorio.")
    if len(cleaned) > max_length:
        raise ValidationError(f"{field} no puede superar {max_length} caracteres.")
    return cleaned


def normalize_username(value: str) -> str:
    username = (value or "").strip().lower()
    if not USERNAME_RE.match(username):
        raise ValidationError(
            "El usuario debe tener de 3 a 30 caracteres: letras minúsculas sin tildes, "
            "números, punto, guion o guion bajo."
        )
    return username


def normalize_location_code(value: str) -> str:
    code = (value or "").strip().upper()
    if not LOCATION_CODE_RE.match(code):
        raise ValidationError("El código de ubicación debe tener de 1 a 5 letras o números.")
    return code


def normalize_shift_time(value: str | None) -> str | None:
    """Hora de entrada en formato HH:MM (24 horas). Vacío significa sin hora definida."""
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if not TIME_RE.match(cleaned):
        raise ValidationError(
            "La hora de entrada debe tener el formato HH:MM (24 horas), por ejemplo 08:00."
        )
    return cleaned


def validate_password(password: str, username: str | None = None) -> None:
    password = password or ""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(
            f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres."
        )
    if username and password.lower() == username.lower():
        raise ValidationError("La contraseña no puede ser igual al usuario.")
