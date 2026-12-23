"""Variantes de un producto: generar combinaciones (colores x tallas), precios y códigos."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.infrastructure.utils import format_cop
from app.services.container import Services
from app.services.product_service import VariantInfo
from app.services.session import SessionContext
from app.services.template_service import TemplateAttributeInfo
from app.ui.common import fill_table, guarded, make_table, parse_pesos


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

        template = next(
            t
            for t in services.templates.list_templates(context, include_inactive=True)
            if t.id == self._detail.template_id
        )
        self._axes = [a for a in template.attributes if a.is_variant_axis]
        self._axis_lists: dict[str, QListWidget] = {}

        self.setWindowTitle(f"Variantes de {self._detail.code}")
        self.resize(1000, 700)

        title = QLabel(f"<b>{self._detail.code}</b> · {self._detail.name}")
        title.setStyleSheet("font-size: 18px;")
        subtitle = QLabel(
            f"{self._detail.template_name}"
            + (f" · {self._detail.brand}" if self._detail.brand else "")
            + f" · Precio base {format_cop(self._detail.price)}"
        )

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._build_generator())

        self._table = make_table(["SKU", "Variante", "Precio", "Códigos de barras", "Estado"])
        layout.addWidget(self._table, 1)
        layout.addLayout(self._build_buttons())

        self._reload_table()

    # ---------- generador (matriz de combinaciones) ----------

    def _build_generator(self) -> QGroupBox:
        group = QGroupBox("Generar variantes: marca los valores y se crean todas las combinaciones")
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
        values = QListWidget()
        values.setMinimumHeight(140)
        self._axis_lists[axis.attribute_id] = values
        add = QPushButton(f"＋ Agregar {axis.name.lower()}")
        add.clicked.connect(lambda _checked=False, a=axis: self._add_axis_value(a))
        box.addWidget(values)
        box.addWidget(add)
        self._load_axis_values(axis, set())
        return group

    def _load_axis_values(self, axis: TemplateAttributeInfo, checked: set[str]) -> None:
        widget = self._axis_lists[axis.attribute_id]
        widget.clear()
        if not axis.catalog_id:
            return
        for value in self._services.catalogs.list_values(self._context, axis.catalog_id):
            item = QListWidgetItem(value.value)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if value.id in checked else Qt.CheckState.Unchecked
            )
            item.setData(Qt.ItemDataRole.UserRole, value.id)
            widget.addItem(item)

    def _checked_ids(self, axis: TemplateAttributeInfo) -> list[str]:
        widget = self._axis_lists[axis.attribute_id]
        ids = []
        for index in range(widget.count()):
            item = widget.item(index)
            if item.checkState() == Qt.CheckState.Checked:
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
            self._load_axis_values(axis, {*self._checked_ids(axis), result.id})

    def _generate(self) -> None:
        axis_values: dict[str, list[str]] = {}
        for axis in self._axes:
            ids = self._checked_ids(axis)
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
        actions = [
            ("Precio de la variante", self._set_price),
            ("Agregar código de barras", self._add_barcode),
            ("Quitar código", self._remove_barcode),
            ("Activar / Desactivar", self._toggle_active),
        ]
        for text, handler in actions:
            button = QPushButton(text)
            button.setEnabled(self._can_edit)
            button.clicked.connect(handler)
            buttons.addWidget(button)
        buttons.addStretch()
        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        return buttons

    def _reload_table(self) -> None:
        self._detail = self._services.products.get_product(self._context, self._product_id)
        fill_table(
            self._table,
            [
                (
                    v.sku,
                    " / ".join(value for _, value in v.attributes) or "Única",
                    format_cop(v.price),
                    ", ".join(v.barcodes) or "—",
                    "Activa" if v.is_active else "Inactiva",
                )
                for v in self._detail.variants
            ],
        )

    def _selected(self) -> VariantInfo | None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._detail.variants):
            QMessageBox.information(self, "Variantes", "Selecciona una variante de la lista.")
            return None
        return self._detail.variants[row]

    def _set_price(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        text, accepted = QInputDialog.getText(
            self,
            "Precio de la variante",
            "Precio en pesos (déjalo vacío para usar el precio del producto):",
        )
        if not accepted:
            return
        price = parse_pesos(text)
        if text.strip() and price is None:
            QMessageBox.warning(self, "Precio", "Escribe un valor como 45000, 45.000 o 45k.")
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.set_variant_price(self._context, variant.id, price),
        )
        if ok:
            self._reload_table()

    def _add_barcode(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        text, accepted = QInputDialog.getText(
            self, "Código de barras", "Escanea o escribe el código:"
        )
        if not accepted:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.add_barcode(self._context, variant.id, text),
        )
        if ok:
            self._reload_table()

    def _remove_barcode(self) -> None:
        variant = self._selected()
        if variant is None:
            return
        if not variant.barcodes:
            QMessageBox.information(self, "Código de barras", "Esta variante no tiene códigos.")
            return
        barcode = variant.barcodes[0]
        if len(variant.barcodes) > 1:
            barcode, accepted = QInputDialog.getItem(
                self, "Quitar código", "Código a quitar:", list(variant.barcodes), 0, False
            )
            if not accepted:
                return
        ok, _ = guarded(
            self,
            lambda: self._services.products.remove_barcode(self._context, barcode),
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
