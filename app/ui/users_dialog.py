"""Administración de usuarios."""

from collections.abc import Callable

from PySide6.QtWidgets import (
    QAbstractItemView,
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


class NewUserDialog(QDialog):
    def __init__(self, roles: list[RoleInfo], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Nuevo usuario")
        self.setMinimumWidth(400)

        self.username = QLineEdit()
        self.full_name = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.role = QComboBox()
        for role in roles:
            self.role.addItem(role.name, role.code)

        form = QFormLayout()
        form.addRow("Usuario", self.username)
        form.addRow("Nombre completo", self.full_name)
        form.addRow("Contraseña temporal", self.password)
        form.addRow("Rol", self.role)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Crear")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("El usuario deberá cambiar la contraseña al ingresar."))
        layout.addWidget(buttons)


class UsersDialog(QDialog):
    def __init__(self, users: UserService, context: SessionContext, parent=None) -> None:
        super().__init__(parent)
        self._users = users
        self._context = context
        self._infos: list[UserInfo] = []
        self.setWindowTitle("Usuarios")
        self.resize(720, 420)

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(["Usuario", "Nombre", "Rol", "Estado"])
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
        close_button = QPushButton("Cerrar")
        close_button.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        for button in (new_button, toggle_button, reset_button):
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
            f"Nueva contraseña temporal para {info.username}:",
            QLineEdit.EchoMode.Password,
        )
        if accepted:
            self._run(lambda: self._users.reset_password(self._context, info.id, password))
