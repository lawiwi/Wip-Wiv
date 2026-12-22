import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.domain.permissions import PERMISSIONS
from app.services.errors import (
    AccountLockedError,
    AuthenticationError,
    PermissionDenied,
    ServiceError,
    ValidationError,
)
from tests.conftest import PASSWORD

ASSIGNED = "Asignada123"


def _first_location_id(services):
    return services.locations.list_active_for_login()[0].id


def _create_and_login(services, owner_ctx, username, role):
    services.users.create_user(
        owner_ctx,
        username=username,
        full_name=f"Usuario {username}",
        password=ASSIGNED,
        role_codes=[role],
    )
    return services.auth.login(username, ASSIGNED, _first_location_id(services))


def test_catalogo_es_idempotente(services, factory):
    services.bootstrap.sync_catalog()
    with factory() as session:
        total = session.scalar(text("SELECT COUNT(*) FROM permissions"))
    assert total == len(PERMISSIONS)


def test_permiso_nuevo_llega_a_los_roles_existentes(services, owner_ctx, factory):
    with factory() as session:
        session.execute(
            text(
                "DELETE FROM role_permissions WHERE permission_id IN "
                "(SELECT id FROM permissions WHERE code = 'shifts.view')"
            )
        )
        session.execute(text("DELETE FROM permissions WHERE code = 'shifts.view'"))
        session.commit()

    services.bootstrap.sync_catalog()

    admin_ctx = _create_and_login(services, owner_ctx, "admin1", "administrator")
    employee_ctx = _create_and_login(services, owner_ctx, "ana", "employee")
    assert admin_ctx.has("shifts.view")
    assert not employee_ctx.has("shifts.view")


def test_primer_uso_solo_ocurre_una_vez(services, owner_ctx):
    assert services.bootstrap.is_first_run() is False
    with pytest.raises(ServiceError):
        services.bootstrap.first_run_setup(
            owner_full_name="Otro",
            owner_username="otro",
            owner_password=PASSWORD,
            locations=[("C", "Local C")],
        )


def test_propietario_tiene_todos_los_permisos(owner_ctx):
    assert owner_ctx.permissions == frozenset(PERMISSIONS)


def test_login_con_clave_incorrecta(services, owner_ctx):
    with pytest.raises(AuthenticationError):
        services.auth.login("dueno", "incorrecta", _first_location_id(services))


def test_usuario_inexistente_da_el_mismo_mensaje(services, owner_ctx):
    location = _first_location_id(services)
    with pytest.raises(AuthenticationError) as wrong_password:
        services.auth.login("dueno", "mala", location)
    with pytest.raises(AuthenticationError) as unknown_user:
        services.auth.login("fantasma", "mala", location)
    assert str(wrong_password.value) == str(unknown_user.value)


def test_bloqueo_tras_cinco_fallos(services, owner_ctx):
    location = _first_location_id(services)
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            services.auth.login("dueno", "mala", location)
    with pytest.raises(AccountLockedError):
        services.auth.login("dueno", PASSWORD, location)


def test_empleado_no_administra_usuarios_ni_ve_costos(services, owner_ctx):
    ctx = _create_and_login(services, owner_ctx, "ana", "employee")
    assert not ctx.has("users.manage")
    assert not ctx.has("reports.costs.view")
    assert not ctx.has("shifts.view")
    assert ctx.has("sales.create")
    with pytest.raises(PermissionDenied):
        services.users.list_users(ctx)


def test_administrador_no_puede_crear_propietarios(services, owner_ctx):
    admin_ctx = _create_and_login(services, owner_ctx, "admin1", "administrator")
    assert admin_ctx.has("users.manage")
    assert not admin_ctx.has("roles.manage")
    with pytest.raises(PermissionDenied):
        services.users.create_user(
            admin_ctx,
            username="otro",
            full_name="Otro Propietario",
            password=ASSIGNED,
            role_codes=["owner"],
        )


def test_administrador_no_puede_desactivar_propietario(services, owner_ctx):
    admin_ctx = _create_and_login(services, owner_ctx, "admin1", "administrator")
    owner = next(u for u in services.users.list_users(admin_ctx) if u.username == "dueno")
    with pytest.raises(PermissionDenied):
        services.users.set_active(admin_ctx, owner.id, False)


def test_no_puedes_desactivarte_a_ti_mismo(services, owner_ctx):
    with pytest.raises(ValidationError):
        services.users.set_active(owner_ctx, owner_ctx.user_id, False)


def test_usuario_inactivo_no_puede_entrar(services, owner_ctx):
    _create_and_login(services, owner_ctx, "ana", "employee")
    ana = next(u for u in services.users.list_users(owner_ctx) if u.username == "ana")
    services.users.set_active(owner_ctx, ana.id, False)
    with pytest.raises(AuthenticationError):
        services.auth.login("ana", ASSIGNED, _first_location_id(services))


def test_empleado_no_puede_cambiar_su_contrasena(services, owner_ctx):
    ctx = _create_and_login(services, owner_ctx, "ana", "employee")
    assert ctx.must_change_password is False
    assert not ctx.has("account.change_password")
    with pytest.raises(PermissionDenied):
        services.auth.change_own_password(ctx, ASSIGNED, "NuevaClave456")


def test_administrador_puede_cambiar_su_contrasena(services, owner_ctx):
    ctx = _create_and_login(services, owner_ctx, "admin1", "administrator")
    services.auth.change_own_password(ctx, ASSIGNED, "NuevaClave456")
    location = _first_location_id(services)
    assert services.auth.login("admin1", "NuevaClave456", location).user_id == ctx.user_id
    with pytest.raises(AuthenticationError):
        services.auth.login("admin1", ASSIGNED, location)


def test_restablecer_contrasena_la_deja_fija_y_desbloquea(services, owner_ctx):
    _create_and_login(services, owner_ctx, "ana", "employee")
    location = _first_location_id(services)
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            services.auth.login("ana", "mala", location)
    ana = next(u for u in services.users.list_users(owner_ctx) if u.username == "ana")
    services.users.reset_password(owner_ctx, ana.id, "Reinicio789")
    ctx = services.auth.login("ana", "Reinicio789", location)
    assert ctx.must_change_password is False


def test_ubicaciones(services, owner_ctx):
    employee_ctx = _create_and_login(services, owner_ctx, "ana", "employee")
    with pytest.raises(PermissionDenied):
        services.locations.create(employee_ctx, "C", "Local C")

    services.locations.create(owner_ctx, "c", "Local C")
    with pytest.raises(ValidationError):
        services.locations.create(owner_ctx, "C", "Otro nombre")
    with pytest.raises(ValidationError):
        services.locations.create(owner_ctx, "D", "  local   c ")


def test_no_se_puede_desactivar_la_ultima_ubicacion(services, owner_ctx):
    locations = services.locations.list_all(owner_ctx)
    services.locations.set_active(owner_ctx, locations[0].id, False)
    with pytest.raises(ValidationError):
        services.locations.set_active(owner_ctx, locations[1].id, False)


def test_auditoria_registra_el_inicio_de_sesion(services, owner_ctx, factory):
    with factory() as session:
        total = session.scalar(
            text("SELECT COUNT(*) FROM audit_events WHERE action = 'auth.login_success'")
        )
    assert total >= 1
    events = services.audit.list_recent(owner_ctx)
    assert any(e.action == "system.first_run" for e in events)


def test_auditoria_es_inmutable(owner_ctx, factory):
    with factory() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("UPDATE audit_events SET action = 'manipulado'"))
    with factory() as session:
        with pytest.raises(DBAPIError):
            session.execute(text("DELETE FROM audit_events"))
