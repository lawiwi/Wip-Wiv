"""Configuración y rutas de datos persistentes (fuera del código fuente)."""

import os
from dataclasses import dataclass
from pathlib import Path

APP_NAME = "Wip-Wiv"
ENV_DATA_DIR = "WIPWIV_DATA_DIR"


def _default_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home()
    return base / APP_NAME


@dataclass(frozen=True)
class Settings:
    data_dir: Path

    @property
    def db_dir(self) -> Path:
        return self.data_dir / "db"

    @property
    def db_path(self) -> Path:
        return self.db_dir / "wipwiv.db"

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.db_path.as_posix()}"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def receipts_dir(self) -> Path:
        return self.data_dir / "receipts"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    def ensure_directories(self) -> None:
        for folder in (
            self.db_dir,
            self.backups_dir,
            self.logs_dir,
            self.receipts_dir,
            self.images_dir,
        ):
            folder.mkdir(parents=True, exist_ok=True)


def get_settings(data_dir: Path | None = None) -> Settings:
    """Devuelve la configuración. Prioridad: argumento > variable de entorno > %APPDATA%."""
    if data_dir is None:
        env_value = os.environ.get(ENV_DATA_DIR)
        data_dir = Path(env_value) if env_value else _default_data_dir()
    return Settings(data_dir=Path(data_dir))
