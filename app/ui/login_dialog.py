"""Pantalla de inicio de sesión."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from app.services.auth_service import AuthService
from app.services.errors import ServiceError
from app.services.location_service import LocationService
from app.services.session import SessionContext


class LoginDialog(QDialog):
    def __init__(self, auth: AuthService, locations: LocationService, parent=None) -> None:
        super().__init__(parent)
        self._auth = auth
        self.context: SessionContext | None = None
        self.setWindowTitle("Wip-Wiv: iniciar sesión")
        self.setMinimumWidth(380)

        self._username = QLineEdit()
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.EchoMode.Password)
        self._location = QComboBox()
        for location in locations.list_active_for_login():
            self._location.addItem(f"{location.code} - {location.name}", location.id)

        form = QFormLayout()
        form.addRow("Usuario", self._username)
        form.addRow("Contraseña", self._password)
        form.addRow("Ubicación", self._location)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Ingresar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Salir")
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _submit(self) -> None:
        try:
            self.context = self._auth.login(
                self._username.text(), self._password.text(), self._location.currentData()
            )
        except ServiceError as exc:
            QMessageBox.warning(self, "No se pudo ingresar", str(exc))
            self._password.clear()
            return
        self.accept()
