"""Recuperación local de acceso, por si se pierde la contraseña del propietario.

Se ejecuta en el computador principal, con el entorno virtual activo:

    python -m app.tools.recover_access

Deja constancia en la auditoría (evento system.access_recovered).
"""

import getpass

from app.infrastructure.config import get_settings
from app.infrastructure.database import create_db_engine, create_session_factory, session_scope
from app.infrastructure.security import hash_password
from app.repositories import security_repository as repo
from app.services.audit_service import record_event
from app.services.errors import ServiceError
from app.services.validation import normalize_username, validate_password


def main() -> int:
    settings = get_settings()
    if not settings.db_path.exists():
        print(f"No se encontró la base de datos en: {settings.db_path}")
        return 1

    engine = create_db_engine(settings.db_path)
    factory = create_session_factory(engine)

    print("=== Recuperación de acceso de Wip-Wiv ===")
    print(f"Base de datos: {settings.db_path}\n")
    with session_scope(factory) as session:
        for user in repo.list_users(session):
            roles = ", ".join(role.name for role in user.roles)
            state = "activo" if user.is_active else "INACTIVO"
            print(f" - {user.username:<20} {roles:<20} {state}")

    try:
        username = normalize_username(input("\nUsuario a recuperar: "))
        new_password = getpass.getpass("Nueva contraseña: ")
        if new_password != getpass.getpass("Repite la contraseña: "):
            print("Las contraseñas no coinciden.")
            return 1
        validate_password(new_password, username)
    except ServiceError as exc:
        print(f"Error: {exc}")
        return 1

    if input("Escribe RECUPERAR para confirmar: ").strip() != "RECUPERAR":
        print("Cancelado.")
        return 1

    with session_scope(factory) as session:
        user = repo.get_user_by_username(session, username)
        if user is None:
            print("Ese usuario no existe.")
            return 1

        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        user.failed_login_attempts = 0
        user.locked_until = None

        reactivated = False
        if not user.is_active:
            answer = input("El usuario está inactivo. ¿Reactivarlo? (s/n): ")
            if answer.strip().lower() == "s":
                user.is_active = True
                reactivated = True

        record_event(
            session,
            "system.access_recovered",
            entity_type="user",
            entity_id=user.id,
            details={
                "username": username,
                "method": "herramienta_local",
                "os_user": getpass.getuser(),
                "reactivated": reactivated,
            },
        )

    print(f"\nListo: se restableció la contraseña de '{username}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
