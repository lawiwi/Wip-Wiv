from datetime import UTC, datetime

import pytest

from app.infrastructure.utils import LOCAL_TZ
from app.services.errors import PermissionDenied, ValidationError
from app.services.shift_service import compute_late_minutes, summarize_by_user

ASSIGNED = "Asignada123"


def _today():
    return datetime.now(LOCAL_TZ).date()


def _location_id(services):
    return services.locations.list_active_for_login()[0].id


def _employee(services, owner_ctx, *, tracks=True, start_time="08:00"):
    services.users.create_user(
        owner_ctx,
        username="ana",
        full_name="Ana Pérez",
        password=ASSIGNED,
        role_codes=["employee"],
        tracks_shifts=tracks,
        shift_start_time=start_time if tracks else None,
    )
    return services.auth.login("ana", ASSIGNED, _location_id(services))


def test_llegada_tarde_pasada_la_tolerancia():
    # 13:25 UTC = 08:25 en Colombia
    scheduled, late = compute_late_minutes(datetime(2026, 12, 21, 13, 25, tzinfo=UTC), "08:00")
    assert late == 25
    assert scheduled == "2026-12-21T13:00:00.000+00:00"


def test_dentro_de_la_tolerancia_o_antes_no_es_tarde():
    assert compute_late_minutes(datetime(2026, 12, 21, 13, 5, tzinfo=UTC), "08:00")[1] == 0
    assert compute_late_minutes(datetime(2026, 12, 21, 12, 30, tzinfo=UTC), "08:00")[1] == 0


def test_sin_hora_de_entrada_no_se_calcula_retraso():
    assert compute_late_minutes(datetime(2026, 12, 21, 20, 0, tzinfo=UTC), None) == (None, 0)


def test_turno_se_abre_y_se_cierra(services, owner_ctx):
    ctx = _employee(services, owner_ctx)
    assert ctx.shift_id is not None

    shifts = services.shifts.list_shifts(owner_ctx, _today(), _today())
    assert len(shifts) == 1
    assert shifts[0].is_open

    services.auth.logout(ctx)
    shifts = services.shifts.list_shifts(owner_ctx, _today(), _today())
    assert not shifts[0].is_open
    assert shifts[0].end_reason == "logout"


def test_usuario_sin_registro_de_turnos(services, owner_ctx):
    ctx = _employee(services, owner_ctx, tracks=False)
    assert ctx.shift_id is None
    assert services.shifts.list_shifts(owner_ctx, _today(), _today()) == []


def test_turno_abandonado_se_cierra_en_el_siguiente_ingreso(services, owner_ctx):
    _employee(services, owner_ctx)  # entra y nunca cierra sesión
    services.auth.login("ana", ASSIGNED, _location_id(services))

    shifts = services.shifts.list_shifts(owner_ctx, _today(), _today())
    assert len(shifts) == 2
    assert sum(shift.is_open for shift in shifts) == 1
    assert {shift.end_reason for shift in shifts} == {None, "auto_closed"}
    # El segundo ingreso del día nunca cuenta como llegada tarde
    assert shifts[0].late_minutes == 0


def test_solo_quien_tiene_permiso_ve_los_turnos(services, owner_ctx):
    ctx = _employee(services, owner_ctx)
    with pytest.raises(PermissionDenied):
        services.shifts.list_shifts(ctx, _today(), _today())


def test_rango_de_fechas_invalido(services, owner_ctx):
    with pytest.raises(ValidationError):
        services.shifts.list_shifts(owner_ctx, _today(), _today().replace(year=2020))


def test_hora_de_entrada_invalida(services, owner_ctx):
    with pytest.raises(ValidationError):
        services.users.create_user(
            owner_ctx,
            username="ana",
            full_name="Ana Pérez",
            password=ASSIGNED,
            role_codes=["employee"],
            tracks_shifts=True,
            shift_start_time="25:99",
        )


def test_resumen_por_usuario(services, owner_ctx):
    ctx = _employee(services, owner_ctx)
    services.auth.logout(ctx)
    second = services.auth.login("ana", ASSIGNED, _location_id(services))
    services.auth.logout(second)

    summary = summarize_by_user(services.shifts.list_shifts(owner_ctx, _today(), _today()))
    assert len(summary) == 1
    assert summary[0].username == "ana"
    assert summary[0].shifts_count == 2
