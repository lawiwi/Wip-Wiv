from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.infrastructure.config import ENV_DATA_DIR, get_settings
from app.infrastructure.database import create_db_engine, create_session_factory
from app.services.container import build_services

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "ClaveSegura123"


@pytest.fixture
def factory(tmp_path, monkeypatch):
    """Base temporal creada con las migraciones reales de Alembic."""
    monkeypatch.setenv(ENV_DATA_DIR, str(tmp_path))
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(config, "head")
    engine = create_db_engine(get_settings().db_path)
    yield create_session_factory(engine)
    engine.dispose()


@pytest.fixture
def services(factory):
    services = build_services(factory)
    services.bootstrap.sync_catalog()
    return services


@pytest.fixture
def location_id(services):
    return None  # se completa tras el primer uso (ver owner_ctx)


@pytest.fixture
def owner_ctx(services):
    services.bootstrap.first_run_setup(
        owner_full_name="Propietario Prueba",
        owner_username="dueno",
        owner_password=PASSWORD,
        locations=[("A", "Local A"), ("B", "Local B")],
    )
    first_location = services.locations.list_active_for_login()[0]
    return services.auth.login("dueno", PASSWORD, first_location.id)
