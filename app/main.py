"""Punto de entrada de Wip-Wiv. Ejecutar con: python -m app.main"""

import logging
import sys

from PySide6.QtWidgets import QApplication

from app import __version__
from app.infrastructure.config import get_settings
from app.infrastructure.database import create_db_engine
from app.infrastructure.health_check import run_database_check
from app.infrastructure.logging_config import setup_logging
from app.ui.error_handler import install_exception_hook
from app.ui.main_window import MainWindow

logger = logging.getLogger(__name__)


def main() -> int:
    settings = get_settings()
    settings.ensure_directories()
    setup_logging(settings.logs_dir)
    install_exception_hook()
    logger.info("Iniciando Wip-Wiv %s (datos en %s)", __version__, settings.data_dir)

    engine = create_db_engine(settings.db_path)

    qt_app = QApplication(sys.argv)
    window = MainWindow(str(settings.data_dir), lambda: run_database_check(engine))
    window.show()
    return qt_app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
