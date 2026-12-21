"""Errores de negocio: sus mensajes pueden mostrarse directamente al usuario."""


class ServiceError(Exception):
    """Error de negocio base."""


class ValidationError(ServiceError):
    """Datos inválidos."""


class NotFoundError(ServiceError):
    """Registro inexistente."""


class AuthenticationError(ServiceError):
    """Credenciales incorrectas."""


class AccountLockedError(AuthenticationError):
    """Cuenta bloqueada temporalmente por intentos fallidos."""


class PermissionDenied(ServiceError):
    """El usuario no tiene permiso para la acción."""
