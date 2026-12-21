"""Ventana principal básica de Wip-Wiv."""

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self, data_dir: str, on_db_check: Callable[[], str]) -> None:
        super().__init__()
        self._on_db_check = on_db_check

        self.setWindowTitle("Wip-Wiv")
        self.resize(720, 420)

        title = QLabel("Wip-Wiv")
        title.setStyleSheet("font-size: 28px; font-weight: bold;")
        subtitle = QLabel("Inventario y ventas")

        data_label = QLabel(f"Carpeta de datos: {data_dir}")
        data_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._result = QLabel("Aún no se ha probado la base de datos.")
        self._result.setWordWrap(True)

        button = QPushButton("Probar base de datos")
        button.clicked.connect(self._run_check)

        layout = QVBoxLayout()
        for widget in (title, subtitle, data_label, button, self._result):
            layout.addWidget(widget)
        layout.addStretch()

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    def _run_check(self) -> None:
        try:
            self._result.setText(self._on_db_check())
        except Exception as exc:
            logger.exception("Falló la prueba de base de datos")
            self._result.setText(f"ERROR: {exc}")
