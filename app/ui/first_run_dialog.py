"""Configuración inicial: ubicaciones y usuario propietario."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from app.services.bootstrap_service import BootstrapService
from app.services.errors import ServiceError


def _password_field() -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    return field


class FirstRunDialog(QDialog):
    def __init__(self, bootstrap: BootstrapService, parent=None) -> None:
        super().__init__(parent)
        self._bootstrap = bootstrap
        self.setWindowTitle("Configuración inicial de Wip-Wiv")
        self.setMinimumWidth(480)

        self._loc1_code = QLineEdit("A")
        self._loc1_name = QLineEdit()
        self._loc2_code = QLineEdit("B")
        self._loc2_name = QLineEdit()
        self._owner_name = QLineEdit()
        self._owner_user = QLineEdit()
        self._password = _password_field()
        self._confirm = _password_field()

        form = QFormLayout()
        form.addRow(QLabel("<b>Ubicaciones</b>"))
        form.addRow("Código de la ubicación 1", self._loc1_code)
        form.addRow("Nombre de la ubicación 1", self._loc1_name)
        form.addRow("Código de la ubicación 2 (opcional)", self._loc2_code)
        form.addRow("Nombre de la ubicación 2 (opcional)", self._loc2_name)
        form.addRow(QLabel("<b>Usuario propietario</b>"))
        form.addRow("Nombre completo", self._owner_name)
        form.addRow("Usuario", self._owner_user)
        form.addRow("Contraseña", self._password)
        form.addRow("Confirmar contraseña", self._confirm)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Guardar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _submit(self) -> None:
        if self._password.text() != self._confirm.text():
            QMessageBox.warning(self, "Contraseña", "Las contraseñas no coinciden.")
            return

        locations = [(self._loc1_code.text(), self._loc1_name.text())]
        if self._loc2_name.text().strip():
            locations.append((self._loc2_code.text(), self._loc2_name.text()))

        try:
            self._bootstrap.first_run_setup(
                owner_full_name=self._owner_name.text(),
                owner_username=self._owner_user.text(),
                owner_password=self._password.text(),
                locations=locations,
            )
        except ServiceError as exc:
            QMessageBox.warning(self, "No se pudo guardar", str(exc))
            return
        self.accept()
