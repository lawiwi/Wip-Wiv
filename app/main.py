"""Punto de entrada de Wip-Wiv. Ejecutar con: python -m app.main"""

import logging
import sys

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from sqlalchemy.exc import OperationalError

from app import __version__
from app.infrastructure.config import get_settings
from app.infrastructure.database import create_db_engine, create_session_factory
from app.infrastructure.health_check import run_database_check
from app.infrastructure.logging_config import setup_logging
from app.services.container import build_services
from app.ui.change_password_dialog import ChangePasswordDialog
from app.ui.error_handler import install_exception_hook
from app.ui.first_run_dialog import FirstRunDialog
from app.ui.login_dialog import LoginDialog
from app.ui.main_window import MainWindow

logger = logging.getLogger(__name__)


def main() -> int:
    settings = get_settings()
    settings.ensure_directories()
    setup_logging(settings.logs_dir)
    install_exception_hook()
    logger.info("Iniciando Wip-Wiv %s (datos en %s)", __version__, settings.data_dir)

    qt_app = QApplication(sys.argv)
    qt_app.setQuitOnLastWindowClosed(False)

    engine = create_db_engine(settings.db_path)
    services = build_services(create_session_factory(engine))

    try:
        services.bootstrap.sync_catalog()
    except OperationalError:
        logger.exception("La base de datos no está preparada")
        QMessageBox.critical(
            None,
            "Base de datos sin preparar",
            "La base de datos no está actualizada.\n\n"
            "Cierra la aplicación y ejecuta en la terminal:\nalembic upgrade head",
        )
        return 1

    if services.bootstrap.is_first_run():
        first_run = FirstRunDialog(services.bootstrap)
        if first_run.exec() != QDialog.DialogCode.Accepted:
            return 0

    while True:
        login = LoginDialog(services.auth, services.locations)
        if login.exec() != QDialog.DialogCode.Accepted or login.context is None:
            return 0
        context = login.context

        if context.must_change_password:
            change = ChangePasswordDialog(services.auth, context, forced=True)
            if change.exec() != QDialog.DialogCode.Accepted:
                services.auth.logout(context)
                continue

        window = MainWindow(
            context, services, str(settings.data_dir), lambda: run_database_check(engine)
        )
        window.show()
        qt_app.exec()
        if not window.logout_requested:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
