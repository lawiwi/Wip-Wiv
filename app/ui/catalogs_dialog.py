"""Catálogos: mantenimiento de colores, tallas, marcas y otros tipos de variante."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.infrastructure.utils import normalize_text
from app.services.catalog_admin_service import CatalogValueInfo, usage_message
from app.services.container import Services
from app.services.session import SessionContext
from app.ui.common import guarded
from app.ui.value_list import ID_ROLE, ValueListWidget


class CatalogsDialog(QDialog):
    def __init__(self, services: Services, context: SessionContext, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._context = context
        self._admin = services.catalog_admin
        self._can_edit = context.has("products.edit")
        self._can_delete = context.has("products.archive")
        self._catalogs = []
        self._values: list[CatalogValueInfo] = []
        self.setWindowTitle("Catálogos")
        self.resize(1000, 640)

        # --- izquierda: lista de catálogos ---
        self._catalog_list = QListWidget()
        self._catalog_list.currentRowChanged.connect(self._on_catalog_changed)
        new_type = QPushButton("＋ Nuevo tipo de variante")
        new_type.setEnabled(self._can_edit)
        new_type.clicked.connect(self._new_variant_type)

        left = QVBoxLayout()
        left.addWidget(QLabel("<b>Catálogos</b>"))
        left.addWidget(self._catalog_list, 1)
        left.addWidget(new_type)

        # --- derecha: valores del catálogo ---
        self._filter = QLineEdit()
        self._filter.setPlaceholderText("Buscar en este catálogo")
        self._filter.setClearButtonEnabled(True)
        self._filter.textChanged.connect(lambda _text: self._apply_filter())

        self._value_list = ValueListWidget(can_delete=self._can_delete)
        self._value_list.delete_requested.connect(self._delete_row)
        self._value_list.order_changed.connect(lambda: QTimer.singleShot(0, self._save_order))

        hint = QLabel("☰ arrastra para ordenar   ·   🗑 elimina (solo si ningún producto lo usa)")
        actions = [
            ("Agregar", self._add, self._can_edit),
            ("Renombrar", self._rename, self._can_edit),
            ("Fijar / Quitar fijo", self._toggle_pin, self._can_edit),
            ("Ordenar A–Z", self._sort, self._can_edit),
            ("Activar / Desactivar", self._toggle_active, self._can_edit),
            ("Reemplazar por…", self._replace, self._can_delete),
        ]
        grid = QGridLayout()
        for index, (text, handler, enabled) in enumerate(actions):
            button = QPushButton(text)
            button.setEnabled(enabled)
            button.clicked.connect(lambda _checked=False, h=handler: h())
            grid.addWidget(button, index // 3, index % 3)

        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)

        right = QVBoxLayout()
        right.addWidget(self._filter)
        right.addWidget(hint)
        right.addWidget(self._value_list, 1)
        right.addLayout(grid)
        right.addWidget(close)

        layout = QHBoxLayout(self)
        layout.addLayout(left, 1)
        layout.addLayout(right, 3)

        self._load_catalogs()

    # ---------- carga ----------

    def _load_catalogs(self, select_name: str | None = None) -> None:
        self._catalogs = self._services.catalogs.list_catalogs(self._context)
        self._catalog_list.blockSignals(True)
        self._catalog_list.clear()
        for catalog in self._catalogs:
            self._catalog_list.addItem(catalog.name)
        self._catalog_list.blockSignals(False)
        if self._catalogs:
            row = next((i for i, c in enumerate(self._catalogs) if c.name == select_name), 0)
            self._catalog_list.setCurrentRow(row)
            self._on_catalog_changed(row)

    def _current_catalog(self):
        row = self._catalog_list.currentRow()
        return self._catalogs[row] if 0 <= row < len(self._catalogs) else None

    def _on_catalog_changed(self, _row: int) -> None:
        self._filter.blockSignals(True)
        self._filter.clear()
        self._filter.blockSignals(False)
        self._reload_values()

    def _reload_values(self, keep_id: str | None = None) -> None:
        catalog = self._current_catalog()
        if catalog is None:
            self._values = []
        else:
            self._values = self._admin.list_values(self._context, catalog.id, True)
        self._apply_filter(keep_id)

    def _apply_filter(self, keep_id: str | None = None) -> None:
        needle = normalize_text(self._filter.text())
        # Con un filtro activo no se puede reordenar (la lista estaría incompleta)
        self._value_list.set_reorder_enabled(self._can_edit and not needle)
        self._value_list.clear()
        for value in self._values:
            if needle not in normalize_text(value.value):
                continue
            text = ("★ " if value.is_pinned else "") + value.value
            if not value.is_active:
                text += "   (desactivado)"
            item = QListWidgetItem(text)
            item.setData(ID_ROLE, value.id)
            self._value_list.addItem(item)
            if value.id == keep_id:
                self._value_list.setCurrentItem(item)

    def _selected(self) -> CatalogValueInfo | None:
        item = self._value_list.currentItem()
        if item is not None:
            value_id = item.data(ID_ROLE)
            found = next((v for v in self._values if v.id == value_id), None)
            if found is not None:
                return found
        QMessageBox.information(self, "Catálogos", "Selecciona un valor de la lista.")
        return None

    # ---------- acciones ----------

    def _new_variant_type(self) -> None:
        text, accepted = QInputDialog.getText(
            self, "Nuevo tipo de variante", "Nombre (por ejemplo: Diseño, Capacidad):"
        )
        if not accepted:
            return
        ok, _ = guarded(self, lambda: self._admin.create_variant_type(self._context, text))
        if ok:
            self._load_catalogs(select_name=text.strip())

    def _add(self) -> None:
        catalog = self._current_catalog()
        if catalog is None:
            return
        text, accepted = QInputDialog.getText(
            self, "Agregar valor", f"Nuevo valor de {catalog.name}:"
        )
        if not accepted:
            return
        ok, result = guarded(
            self, lambda: self._services.catalogs.add_value(self._context, catalog.id, text)
        )
        if not ok:
            return
        if not result.created:
            QMessageBox.information(self, "Catálogos", "Ese valor ya existía.")
        self._reload_values(keep_id=result.id)

    def _rename(self) -> None:
        value = self._selected()
        if value is None:
            return
        text, accepted = QInputDialog.getText(
            self, "Renombrar", "Nuevo nombre:", QLineEdit.EchoMode.Normal, value.value
        )
        if not accepted:
            return
        ok, _ = guarded(self, lambda: self._admin.rename_value(self._context, value.id, text))
        if ok:
            self._reload_values(keep_id=value.id)

    def _toggle_pin(self) -> None:
        value = self._selected()
        if value is None:
            return
        ok, _ = guarded(
            self, lambda: self._admin.set_pinned(self._context, value.id, not value.is_pinned)
        )
        if ok:
            self._reload_values(keep_id=value.id)

    def _save_order(self) -> None:
        """Se llama después de arrastrar una fila: guarda el nuevo orden."""
        catalog = self._current_catalog()
        if catalog is None:
            return
        current = self._value_list.currentItem()
        keep_id = current.data(ID_ROLE) if current is not None else None
        ids = self._value_list.item_ids()
        guarded(self, lambda: self._admin.reorder(self._context, catalog.id, ids))
        self._reload_values(keep_id=keep_id)  # también restaura la lista si hubo un error

    def _sort(self) -> None:
        catalog = self._current_catalog()
        if catalog is None:
            return
        answer = QMessageBox.question(
            self,
            "Ordenar A–Z",
            "Se ordenará todo el catálogo de la A a la Z (los números van primero y los "
            "valores fijados ★ siguen arriba). ¿Continuar?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        ok, _ = guarded(self, lambda: self._admin.sort_alphabetically(self._context, catalog.id))
        if ok:
            self._reload_values()

    def _toggle_active(self) -> None:
        value = self._selected()
        if value is None:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.catalogs.set_value_active(
                self._context, value.id, not value.is_active
            ),
        )
        if ok:
            self._reload_values(keep_id=value.id)

    def _replace(self, value: CatalogValueInfo | None = None) -> None:
        value = value or self._selected()
        if value is None:
            return
        candidates = [v for v in self._values if v.id != value.id and v.is_active]
        if not candidates:
            QMessageBox.information(self, "Catálogos", "No hay otro valor activo para reemplazar.")
            return
        names = [v.value for v in candidates]
        choice, accepted = QInputDialog.getItem(
            self,
            "Reemplazar valor",
            f"Todo lo que usa «{value.value}» pasará a usar:",
            names,
            0,
            False,
        )
        if not accepted:
            return
        target = candidates[names.index(choice)]
        answer = QMessageBox.question(
            self,
            "Reemplazar valor",
            f"¿Cambiar «{value.value}» por «{target.value}» en todos los productos?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        ok, result = guarded(
            self, lambda: self._admin.replace_value(self._context, value.id, target.id)
        )
        if not ok:
            return
        self._reload_values(keep_id=value.id)
        QMessageBox.information(
            self,
            "Reemplazo listo",
            f"Se actualizaron {result.variants} variante(s), {result.properties} propiedad(es) "
            f"y {result.brands} marca(s).",
        )
        if self._can_delete:
            again = QMessageBox.question(
                self, "Eliminar", f"¿Quieres eliminar ahora «{value.value}»?"
            )
            if again == QMessageBox.StandardButton.Yes:
                self._delete_value(value)

    def _delete_row(self, row: int) -> None:
        """Clic en la caneca de una fila."""
        self._value_list.setCurrentRow(row)
        value = self._selected()
        if value is None:
            return
        ok, usage = guarded(self, lambda: self._admin.value_usage(self._context, value.id))
        if not ok:
            return
        if usage.in_use:
            answer = QMessageBox.question(
                self,
                "Valor en uso",
                f"«{value.value}» está en uso y no se puede eliminar:\n\n"
                f"{usage_message(usage, limit=12)}\n\n"
                "¿Quieres reemplazarlo por otro valor ahora?",
            )
            if answer == QMessageBox.StandardButton.Yes:
                self._replace(value)
            return
        self._delete_value(value)

    def _delete_value(self, value: CatalogValueInfo) -> None:
        answer = QMessageBox.question(
            self,
            "Eliminar valor",
            f"¿Seguro que quieres eliminar «{value.value}»? Esta acción no se puede deshacer.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        ok, _ = guarded(self, lambda: self._admin.delete_value(self._context, value.id))
        if ok:
            self._reload_values()
