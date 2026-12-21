import uuid
from datetime import UTC, datetime

import pytest

from app.infrastructure.utils import format_cop, new_uuid, to_local, utc_now_iso


def test_new_uuid_es_v7_y_unico():
    ids = {new_uuid() for _ in range(1000)}
    assert len(ids) == 1000
    sample = next(iter(ids))
    assert len(sample) == 36
    assert uuid.UUID(sample).version == 7


def test_utc_now_iso_termina_en_utc():
    assert utc_now_iso().endswith("+00:00")


def test_to_local_usa_hora_de_colombia():
    momento = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert to_local(momento).hour == 7


def test_to_local_rechaza_fechas_sin_zona():
    with pytest.raises(ValueError):
        to_local(datetime(2026, 1, 1, 12, 0))


def test_format_cop():
    assert format_cop(1234567) == "$ 1.234.567"
    assert format_cop(0) == "$ 0"
    assert format_cop(-1500) == "-$ 1.500"


def test_format_cop_rechaza_float():
    with pytest.raises(TypeError):
        format_cop(10.5)
