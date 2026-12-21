"""Manejo global de excepciones no controladas en la interfaz."""

import logging
import sys
import traceback

from PySide6.QtWidgets import QApplication, QMessageBox

logger = logging.getLogger(__name__)


def _handle_exception(exc_type, exc_value, exc_tb) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        return

    logger.critical("Excepción no controlada", exc_info=(exc_type, exc_value, exc_tb))

    if QApplication.instance() is not None:
        box = QMessageBox(
            QMessageBox.Icon.Critical,
            "Error inesperado",
            "Ocurrió un error inesperado. Quedó registrado en el archivo de log.",
        )
        box.setDetailedText("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))
        box.exec()


def install_exception_hook() -> None:
    sys.excepthook = _handle_exception
