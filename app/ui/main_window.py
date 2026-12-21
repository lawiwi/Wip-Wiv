"""Ventana principal de Wip-Wiv."""

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from app.services.container import Services
from app.services.session import SessionContext
from app.ui.users_dialog import UsersDialog

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(
        self,
        context: SessionContext,
        services: Services,
        data_dir: str,
        on_db_check: Callable[[], str],
    ) -> None:
        super().__init__()
        self._context = context
        self._services = services
        self._on_db_check = on_db_check
        self.logout_requested = False

        self.setWindowTitle("Wip-Wiv")
        self.resize(1000, 650)

        title = QLabel("Wip-Wiv")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 30px; font-weight: bold; color: #232A54;")

        subtitle = QLabel("Sistema de inventario y ventas")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        session_label = QLabel(
            f"Usuario: {context.full_name} ({context.username})   |   "
            f"Ubicación: {context.location_name}"
        )
        session_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        data_label = QLabel(f"Carpeta de datos: {data_dir}")
        data_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        data_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._result = QLabel("Aún no se ha probado la base de datos.")
        self._result.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._result.setWordWrap(True)

        check_button = QPushButton("Probar base de datos")
        check_button.clicked.connect(self._run_check)

        layout = QVBoxLayout()
        layout.addStretch()
        for widget in (title, subtitle, session_label, data_label, check_button, self._result):
            layout.addWidget(widget)

        if context.has("users.manage"):
            users_button = QPushButton("Usuarios")
            users_button.clicked.connect(self._open_users)
            layout.addWidget(users_button)

        logout_button = QPushButton("Cerrar sesión")
        logout_button.clicked.connect(self._logout)
        layout.addWidget(logout_button)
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

    def _open_users(self) -> None:
        UsersDialog(self._services.users, self._context, self).exec()

    def _logout(self) -> None:
        self._services.auth.logout(self._context)
        self.logout_requested = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (nombre de Qt)
        event.accept()
        QApplication.quit()
