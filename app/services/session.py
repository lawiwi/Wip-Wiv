"""Contexto de sesión: quién opera, en qué ubicación y con qué permisos."""

from dataclasses import dataclass

from app.services.errors import PermissionDenied


@dataclass(frozen=True)
class SessionContext:
    user_id: str
    username: str
    full_name: str
    location_id: str
    location_name: str
    permissions: frozenset[str]
    must_change_password: bool = False
    shift_id: str | None = None

    def has(self, code: str) -> bool:
        return code in self.permissions

    def require(self, code: str) -> None:
        if code not in self.permissions:
            raise PermissionDenied(f"No tienes permiso para realizar esta acción ({code}).")
