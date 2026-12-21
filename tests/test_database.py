import pytest
from sqlalchemy import text

from app.infrastructure.database import Base, create_db_engine
from app.infrastructure.health_check import run_database_check


@pytest.fixture
def engine(tmp_path):
    engine = create_db_engine(tmp_path / "prueba.db")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


def test_pragmas_activos(engine):
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert connection.execute(text("PRAGMA journal_mode")).scalar().lower() == "wal"


def test_crea_y_consulta_registro(engine):
    assert run_database_check(engine).startswith("OK")
