"""Administración de usuarios."""

from collections.abc import Callable

from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.services.errors import ServiceError
from app.services.session import SessionContext
from app.services.user_service import RoleInfo, UserInfo, UserService


def _ok_cancel(ok_text: str) -> QDialogButtonBox:
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText(ok_text)
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
    return buttons


def _shift_text(info: UserInfo) -> str:
    if not info.tracks_shifts:
        return "No"
    return f"Sí ({info.shift_start_time})" if info.shift_start_time else "Sí"


class NewUserDialog(QDialog):
    def __init__(self, roles: list[RoleInfo], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nuevo usuario")
        self.setMinimumWidth(420)

        self.username = QLineEdit()
        self.full_name = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.role = QComboBox()
        for role in roles:
            self.role.addItem(role.name, role.code)
        self.tracks = QCheckBox("Registrar turnos (entrada y salida)")
        self.tracks.setChecked(True)
        self.start_time = QLineEdit()
        self.start_time.setPlaceholderText("HH:MM, por ejemplo 08:00 (opcional)")

        form = QFormLayout()
        form.addRow("Usuario", self.username)
        form.addRow("Nombre completo", self.full_name)
        form.addRow("Contraseña asignada", self.password)
        form.addRow("Rol", self.role)
        form.addRow(self.tracks)
        form.addRow("Hora de entrada", self.start_time)

        buttons = _ok_cancel("Crear")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(
            QLabel(
                "La contraseña es fija: el empleado no puede cambiarla.\n"
                "Si la olvida, se restablece desde esta pantalla."
            )
        )
        layout.addWidget(buttons)


class ShiftSettingsDialog(QDialog):
    def __init__(self, tracks: bool, start_time: str | None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Horario de turno")
        self.setMinimumWidth(380)

        self.tracks = QCheckBox("Registrar turnos de este usuario")
        self.tracks.setChecked(tracks)
        self.start_time = QLineEdit(start_time or "")
        self.start_time.setPlaceholderText("HH:MM, por ejemplo 08:00 (opcional)")

        form = QFormLayout()
        form.addRow(self.tracks)
        form.addRow("Hora de entrada", self.start_time)

        buttons = _ok_cancel("Guardar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)


class UsersDialog(QDialog):
    def __init__(self, users: UserService, context: SessionContext, parent=None) -> None:
        super().__init__(parent)
        self._users = users
        self._context = context
        self._infos: list[UserInfo] = []
        self.setWindowTitle("Usuarios")
        self.resize(860, 440)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Usuario", "Nombre", "Rol", "Estado", "Turnos"])
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        new_button = QPushButton("Nuevo usuario")
        new_button.clicked.connect(self._new_user)
        toggle_button = QPushButton("Activar / Desactivar")
        toggle_button.clicked.connect(self._toggle_active)
        reset_button = QPushButton("Restablecer contraseña")
        reset_button.clicked.connect(self._reset_password)
        shift_button = QPushButton("Horario de turno")
        shift_button.clicked.connect(self._edit_shift_settings)
        close_button = QPushButton("Cerrar")
        close_button.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        for button in (new_button, toggle_button, reset_button, shift_button):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close_button)

        layout = QVBoxLayout(self)
        layout.addWidget(self._table)
        layout.addLayout(buttons)

        self._refresh()

    def _refresh(self) -> None:
        self._infos = self._users.list_users(self._context)
        self._table.setRowCount(len(self._infos))
        for row, info in enumerate(self._infos):
            values = (
                info.username,
                info.full_name,
                ", ".join(info.role_names),
                "Activo" if info.is_active else "Inactivo",
                _shift_text(info),
            )
            for column, value in enumerate(values):
                self._table.setItem(row, column, QTableWidgetItem(value))

    def _selected(self) -> UserInfo | None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._infos):
            QMessageBox.information(self, "Usuarios", "Selecciona un usuario de la lista.")
            return None
        return self._infos[row]

    def _run(self, action: Callable[[], object]) -> bool:
        try:
            action()
        except ServiceError as exc:
            QMessageBox.warning(self, "No se pudo completar", str(exc))
            return False
        self._refresh()
        return True

    def _new_user(self) -> None:
        dialog = NewUserDialog(self._users.list_assignable_roles(self._context), self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._run(
            lambda: self._users.create_user(
                self._context,
                username=dialog.username.text(),
                full_name=dialog.full_name.text(),
                password=dialog.password.text(),
                role_codes=[dialog.role.currentData()],
                tracks_shifts=dialog.tracks.isChecked(),
                shift_start_time=dialog.start_time.text(),
            )
        )

    def _toggle_active(self) -> None:
        info = self._selected()
        if info is not None:
            self._run(lambda: self._users.set_active(self._context, info.id, not info.is_active))

    def _reset_password(self) -> None:
        info = self._selected()
        if info is None:
            return
        password, accepted = QInputDialog.getText(
            self,
            "Restablecer contraseña",
            f"Nueva contraseña para {info.username}:",
            QLineEdit.EchoMode.Password,
        )
        if accepted:
            self._run(lambda: self._users.reset_password(self._context, info.id, password))

    def _edit_shift_settings(self) -> None:
        info = self._selected()
        if info is None:
            return
        dialog = ShiftSettingsDialog(info.tracks_shifts, info.shift_start_time, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        self._run(
            lambda: self._users.update_shift_settings(
                self._context,
                info.id,
                dialog.tracks.isChecked(),
                dialog.start_time.text(),
            )
        )
