"""Cambio de contraseña (obligatorio en el primer ingreso de un usuario nuevo)."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QVBoxLayout,
)

from app.services.auth_service import AuthService
from app.services.errors import ServiceError
from app.services.session import SessionContext


def _password_field() -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    return field


class ChangePasswordDialog(QDialog):
    def __init__(
        self, auth: AuthService, context: SessionContext, forced: bool = False, parent=None
    ) -> None:
        super().__init__(parent)
        self._auth = auth
        self._context = context
        self.setWindowTitle("Cambiar contraseña")
        self.setMinimumWidth(400)

        self._current = _password_field()
        self._new = _password_field()
        self._confirm = _password_field()

        form = QFormLayout()
        form.addRow("Contraseña actual", self._current)
        form.addRow("Contraseña nueva", self._new)
        form.addRow("Confirmar contraseña nueva", self._confirm)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Cambiar")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        if forced:
            layout.addWidget(QLabel("Debes cambiar tu contraseña antes de continuar."))
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _submit(self) -> None:
        if self._new.text() != self._confirm.text():
            QMessageBox.warning(self, "Contraseña", "Las contraseñas nuevas no coinciden.")
            return
        try:
            self._auth.change_own_password(self._context, self._current.text(), self._new.text())
        except ServiceError as exc:
            QMessageBox.warning(self, "No se pudo cambiar", str(exc))
            return
        self.accept()
