"""Variantes de un producto: generar combinaciones (colores x tallas), precios y costos."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QGroupBox,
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

from app.infrastructure.utils import format_cop, normalize_text
from app.services.container import Services
from app.services.product_service import VariantInfo
from app.services.session import SessionContext
from app.services.template_service import TemplateAttributeInfo
from app.ui.common import fill_table, guarded, make_table, parse_pesos

SEARCH_ROLE = Qt.ItemDataRole.UserRole + 1


class VariantsDialog(QDialog):
    def __init__(
        self, services: Services, context: SessionContext, product_id: str, parent=None
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._context = context
        self._product_id = product_id
        self._detail = services.products.get_product(context, product_id)
        self._can_edit = context.has("products.edit")
        self._can_delete = context.has("products.archive")
        self._can_cost = context.has("reports.costs.view")

        template = next(
            t
            for t in services.templates.list_templates(context, include_inactive=True)
            if t.id == self._detail.template_id
        )
        self._axes = [a for a in template.attributes if a.is_variant_axis]
        self._axis_lists: dict[str, QListWidget] = {}
        self._axis_filters: dict[str, QLineEdit] = {}

        self.setWindowTitle(f"Variantes de {self._detail.code}")
        self.resize(1100, 740)

        title = QLabel(f"<b>{self._detail.code}</b> · {self._detail.name}")
        title.setStyleSheet("font-size: 18px;")
        subtitle_parts = [self._detail.template_name]
        if self._detail.brand:
            subtitle_parts.append(self._detail.brand)
        subtitle_parts.append(f"Precio base {format_cop(self._detail.price)}")
        if self._detail.cost is not None:
            subtitle_parts.append(f"Costo base {format_cop(self._detail.cost)}")
        subtitle = QLabel(" · ".join(subtitle_parts))

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._build_generator())

        headers = ["SKU", "Variante", "Precio"]
        if self._can_cost:
            headers.append("Costo")
        headers.append("Estado")
        self._table = make_table(headers)
        layout.addWidget(self._table, 1)
        layout.addLayout(self._build_buttons())

        self._reload_table()

    # ---------- generador (matriz de combinaciones) ----------

    def _build_generator(self) -> QGroupBox:
        group = QGroupBox(
            "Generar variantes: marca los valores (o arrastra el mouse sobre varios) "
            "y se crean todas las combinaciones"
        )
        box = QVBoxLayout(group)
        if not self._axes:
            box.addWidget(QLabel("Este producto no tiene ejes: tiene una única variante."))
            return group
        if not self._can_edit:
            box.addWidget(QLabel("No tienes permiso para crear variantes."))
            return group

        row = QHBoxLayout()
        for axis in self._axes:
            row.addWidget(self._build_axis_box(axis))
        box.addLayout(row)

        generate = QPushButton("Generar variantes marcadas")
        generate.clicked.connect(self._generate)
        box.addWidget(generate)
        return group

    def _build_axis_box(self, axis: TemplateAttributeInfo) -> QGroupBox:
        group = QGroupBox(axis.name)
        box = QVBoxLayout(group)

        search = QLineEdit()
        search.setPlaceholderText(f"Buscar {axis.name.lower()}…")
        search.setClearButtonEnabled(True)
        search.textChanged.connect(lambda _text, a=axis: self._apply_axis_filter(a))
        self._axis_filters[axis.attribute_id] = search

        values = QListWidget()
        values.setMinimumHeight(150)
        # Cada clic marca o desmarca; arrastrando el mouse se marcan varios de una vez.
        values.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self._axis_lists[axis.attribute_id] = values

        quick = QHBoxLayout()
        select_all = QPushButton("Todas")
        select_all.setToolTip("Marca todas las que se ven (respeta el buscador)")
        select_all.clicked.connect(lambda _checked=False, a=axis: self._select_visible(a))
        select_none = QPushButton("Ninguna")
        select_none.clicked.connect(values.clearSelection)
        quick.addWidget(select_all)
        quick.addWidget(select_none)

        add = QPushButton(f"＋ Agregar {axis.name.lower()}")
        add.clicked.connect(lambda _checked=False, a=axis: self._add_axis_value(a))

        box.addWidget(search)
        box.addLayout(quick)
        box.addWidget(values)
        box.addWidget(add)
        self._load_axis_values(axis, set())
        return group

    def _load_axis_values(self, axis: TemplateAttributeInfo, selected: set[str]) -> None:
        widget = self._axis_lists[axis.attribute_id]
        widget.clear()
        if not axis.catalog_id:
            return
        values = self._services.catalog_admin.list_values(self._context, axis.catalog_id)
        for value in values:
            item = QListWidgetItem(("★ " if value.is_pinned else "") + value.value)
            item.setData(Qt.ItemDataRole.UserRole, value.id)
            item.setData(SEARCH_ROLE, normalize_text(value.value))
            widget.addItem(item)
            item.setSelected(value.id in selected)
        self._apply_axis_filter(axis)

    def _apply_axis_filter(self, axis: TemplateAttributeInfo) -> None:
        needle = normalize_text(self._axis_filters[axis.attribute_id].text())
        widget = self._axis_lists[axis.attribute_id]
        for index in range(widget.count()):
            item = widget.item(index)
            item.setHidden(needle not in item.data(SEARCH_ROLE))

    def _select_visible(self, axis: TemplateAttributeInfo) -> None:
        widget = self._axis_lists[axis.attribute_id]
        for index in range(widget.count()):
            item = widget.item(index)
            if not item.isHidden():
                item.setSelected(True)

    def _selected_ids(self, axis: TemplateAttributeInfo) -> list[str]:
        widget = self._axis_lists[axis.attribute_id]
        ids = []
        for index in range(widget.count()):
            item = widget.item(index)
            if item.isSelected():
                ids.append(item.data(Qt.ItemDataRole.UserRole))
        return ids

    def _add_axis_value(self, axis: TemplateAttributeInfo) -> None:
        text, accepted = QInputDialog.getText(
            self, f"Agregar {axis.name.lower()}", f"Nuevo valor de {axis.name}:"
        )
        if not accepted or not axis.catalog_id:
            return
        ok, result = guarded(
            self,
            lambda: self._services.catalogs.add_value(self._context, axis.catalog_id, text),
        )
        if ok:
            self._load_axis_values(axis, {*self._selected_ids(axis), result.id})

    def _generate(self) -> None:
        axis_values: dict[str, list[str]] = {}
        for axis in self._axes:
            ids = self._selected_ids(axis)
            if not ids:
                QMessageBox.warning(self, "Variantes", f"Marca al menos un valor de {axis.name}.")
                return
            axis_values[axis.attribute_id] = ids

        ok, result = guarded(
            self,
            lambda: self._services.products.generate_variants(
                self._context, self._product_id, axis_values
            ),
        )
        if ok:
            QMessageBox.information(
                self,
                "Variantes",
                f"Se crearon {result.created} variantes nuevas ({result.skipped} ya existían).",
            )
            self._reload_table()

    # ---------- tabla de variantes ----------

    def _build_buttons(self) -> QHBoxLayout:
        buttons = QHBoxLayout()
        actions = [("Precio de la variante", self._set_price, self._can_edit)]
        if self._can_cost:
            actions.append(("Costo de la variante", self._set_cost, self._can_edit))
        actions += [
            ("Activar / Desactivar", self._toggle_active, self._can_edit),
            ("Eliminar variante", self._delete, self._can_delete),
        ]
        for text, handler, enabled in actions:
            button = QPushButton(text)
            button.setEnabled(enabled)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        buttons.addStretch()
        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        return buttons

    def _reload_table(self) -> None:
        self._detail = self._services.products.get_product(self._context, self._product_id)
        rows = []
        for v in self._detail.variants:
            row = [v.sku, " / ".join(value for _, value in v.attributes) or "Única"]
            row.append(format_cop(v.price))
            if self._can_cost:
                row.append(format_cop(v.cost) if v.cost is not None else "—")
            row.append("Activa" if v.is_active else "Inactiva")
            rows.append(tuple(row))
        fill_table(self._table, rows)

    def _selected(self) -> VariantInfo | None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._detail.variants):
            QMessageBox.information(self, "Variantes", "Selecciona una variante de la lista.")
            return None
        return self._detail.variants[row]

    def _ask_pesos(self, title: str, label: str) -> tuple[bool, int | None]:
        """Pide un valor en pesos. Devuelve (se_pudo, valor); vacío significa 'usar el del
        producto'."""
        text, accepted = QInputDialog.getText(self, title, label)
        if not accepted:
            return False, None
        amount = parse_pesos(text)
        if text.strip() and amount is None:
            QMessageBox.warning(self, title, "Escribe un valor como 45000, 45.000 o 45k.")
            return False, None
        return True, amount

    def _set_price(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        proceed, price = self._ask_pesos(
            "Precio de la variante",
            "Precio en pesos (déjalo vacío para usar el precio del producto):",
        )
        if not proceed:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.set_variant_price(self._context, variant.id, price),
        )
        if ok:
            self._reload_table()

    def _set_cost(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        proceed, cost = self._ask_pesos(
            "Costo de la variante",
            "Costo en pesos (déjalo vacío para usar el costo del producto):",
        )
        if not proceed:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.set_variant_cost(self._context, variant.id, cost),
        )
        if ok:
            self._reload_table()

    def _toggle_active(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.set_variant_active(
                self._context, variant.id, not variant.is_active
            ),
        )
        if ok:
            self._reload_table()

    def _delete(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        answer = QMessageBox.question(
            self,
            "Eliminar variante",
            f"¿Seguro que quieres eliminar la variante {variant.sku}?\n\n"
            "Solo se puede eliminar si nunca tuvo existencias registradas. "
            "Esta acción no se puede deshacer (si dudas, mejor desactívala).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.delete_variant(self._context, variant.id),
        )
        if ok:
            self._reload_table()
