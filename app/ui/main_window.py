"""Ventana principal de Wip-Wiv."""

import logging
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

from app.services.container import Services
from app.services.session import SessionContext
from app.services.shift_service import END_APP_CLOSED, END_LOGOUT
from app.ui.catalogs_dialog import CatalogsDialog
from app.ui.change_password_dialog import ChangePasswordDialog
from app.ui.products_dialog import ProductsDialog
from app.ui.search_dialog import SearchDialog
from app.ui.shifts_dialog import ShiftsDialog
from app.ui.users_dialog import UsersDialog

logger = logging.getLogger(__name__)

HEARTBEAT_MS = 60_000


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
        self._session_ended = False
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

        if context.has("products.view"):
            search_button = QPushButton("Buscar productos")
            search_button.clicked.connect(self._open_search)
            layout.addWidget(search_button)

            products_button = QPushButton("Productos")
            products_button.clicked.connect(self._open_products)
            layout.addWidget(products_button)

            catalogs_button = QPushButton("Catálogos")
            catalogs_button.clicked.connect(self._open_catalogs)
            layout.addWidget(catalogs_button)

        if context.has("users.manage"):
            users_button = QPushButton("Usuarios")
            users_button.clicked.connect(self._open_users)
            layout.addWidget(users_button)

        if context.has("shifts.view"):
            shifts_button = QPushButton("Turnos y horas trabajadas")
            shifts_button.clicked.connect(self._open_shifts)
            layout.addWidget(shifts_button)

        if context.has("account.change_password"):
            password_button = QPushButton("Cambiar mi contraseña")
            password_button.clicked.connect(self._open_change_password)
            layout.addWidget(password_button)

        logout_button = QPushButton("Cerrar sesión")
        logout_button.clicked.connect(self._logout)
        layout.addWidget(logout_button)
        layout.addStretch()

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

        # Mientras haya un turno abierto, se marca actividad cada minuto.
        self._timer = QTimer(self)
        self._timer.setInterval(HEARTBEAT_MS)
        self._timer.timeout.connect(self._heartbeat)
        if context.shift_id is not None:
            self._timer.start()

    def _heartbeat(self) -> None:
        try:
            self._services.shifts.heartbeat(self._context)
        except Exception:
            logger.exception("No se pudo actualizar la actividad del turno")

    def _run_check(self) -> None:
        try:
            self._result.setText(self._on_db_check())
        except Exception as exc:
            logger.exception("Falló la prueba de base de datos")
            self._result.setText(f"ERROR: {exc}")

    def _open_search(self) -> None:
        SearchDialog(self._services.products, self._context, self).exec()

    def _open_products(self) -> None:
        ProductsDialog(self._services, self._context, self).exec()

    def _open_catalogs(self) -> None:
        CatalogsDialog(self._services, self._context, self).exec()

    def _open_users(self) -> None:
        UsersDialog(self._services.users, self._context, self).exec()

    def _open_shifts(self) -> None:
        ShiftsDialog(self._services.shifts, self._context, self).exec()

    def _open_change_password(self) -> None:
        ChangePasswordDialog(self._services.auth, self._context, parent=self).exec()

    def _end_session(self, reason: str) -> None:
        if self._session_ended:
            return
        self._session_ended = True
        self._timer.stop()
        self._services.auth.logout(self._context, reason)

    def _logout(self) -> None:
        self._end_session(END_LOGOUT)
        self.logout_requested = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (nombre de Qt)
        self._end_session(END_APP_CLOSED)
        event.accept()
        QApplication.quit()
