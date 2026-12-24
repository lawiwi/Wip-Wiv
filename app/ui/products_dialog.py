"""Lista de productos: crear, editar, archivar y abrir sus variantes y código de barras."""

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.infrastructure.utils import format_cop, normalize_text
from app.services.container import Services
from app.services.product_service import ProductSummary
from app.services.session import SessionContext
from app.ui.barcode_dialog import BarcodeDialog
from app.ui.common import fill_table, guarded, make_table
from app.ui.product_form_dialog import ProductFormDialog
from app.ui.quick_entry_dialog import QuickEntryDialog
from app.ui.variants_dialog import VariantsDialog


def _margin_text(price: int, cost: int) -> str:
    if price <= 0:
        return "—"
    return f"{(price - cost) * 100 // price} %"


class ProductsDialog(QDialog):
    def __init__(self, services: Services, context: SessionContext, parent=None) -> None:
        super().__init__(parent)
        self._services = services
        self._context = context
        self._can_cost = context.has("reports.costs.view")
        self._all: list[ProductSummary] = []
        self._shown: list[ProductSummary] = []
        self.setWindowTitle("Productos")
        self.resize(1180, 580)

        self._filter = QLineEdit()
        self._filter.setPlaceholderText("Filtrar por código, nombre, marca o plantilla")
        self._filter.setClearButtonEnabled(True)
        self._filter.textChanged.connect(self._apply_filter)
        self._archived = QCheckBox("Mostrar archivados")
        self._archived.toggled.connect(self._reload)

        headers = ["Código", "Producto", "Marca", "Plantilla", "Precio"]
        if self._can_cost:
            headers += ["Costo", "Margen"]
        headers += ["Variantes", "Estado"]
        self._table = make_table(headers)
        self._table.doubleClicked.connect(lambda _index: self._open_variants())

        top = QHBoxLayout()
        top.addWidget(self._filter, 1)
        top.addWidget(self._archived)

        buttons = QHBoxLayout()
        actions = [
            ("Nuevo producto", self._new_product, "products.create"),
            ("Editar", self._edit, "products.edit"),
            ("Variantes", self._open_variants, "products.view"),
            ("Entrada rápida", self._open_quick_entry, "products.edit"),
            ("Código de barras", self._open_barcode, "products.view"),
            ("Archivar / Activar", self._toggle_archived, "products.archive"),
        ]
        for text, handler, permission in actions:
            button = QPushButton(text)
            button.setEnabled(context.has(permission))
            button.clicked.connect(handler)
            buttons.addWidget(button)
        buttons.addStretch()
        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self._table, 1)
        layout.addLayout(buttons)

        self._reload()

    def _reload(self) -> None:
        self._all = self._services.products.list_products(
            self._context, include_inactive=self._archived.isChecked()
        )
        self._apply_filter()

    def _apply_filter(self) -> None:
        needle = normalize_text(self._filter.text())
        self._shown = [
            p
            for p in self._all
            if needle in normalize_text(f"{p.code} {p.name} {p.brand or ''} {p.template_name}")
        ]
        rows = []
        for p in self._shown:
            row = [p.code, p.name, p.brand or "—", p.template_name, format_cop(p.price)]
            if self._can_cost:
                cost = p.cost or 0
                row += [format_cop(cost), _margin_text(p.price, cost)]
            row += [str(p.variants_count), "Activo" if p.is_active else "Archivado"]
            rows.append(tuple(row))
        fill_table(self._table, rows)

    def _selected(self) -> ProductSummary | None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._shown):
            QMessageBox.information(self, "Productos", "Selecciona un producto de la lista.")
            return None
        return self._shown[row]

    def _new_product(self) -> None:
        dialog = ProductFormDialog(self._services, self._context, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.product_id is None:
            return
        self._reload()
        answer = QMessageBox.question(
            self,
            "Variantes",
            "Producto creado. ¿Quieres generar ahora las variantes (colores y tallas)?",
        )
        if answer == QMessageBox.StandardButton.Yes:
            VariantsDialog(self._services, self._context, dialog.product_id, self).exec()
            self._reload()

    def _edit(self) -> None:
        product = self._selected()
        if product is None:
            return
        dialog = ProductFormDialog(self._services, self._context, product.id, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._reload()

    def _open_variants(self) -> None:
        product = self._selected()
        if product is None:
            return
        VariantsDialog(self._services, self._context, product.id, self).exec()
        self._reload()

    def _open_quick_entry(self) -> None:
        product = self._selected()
        if product is None:
            return
        QuickEntryDialog(self._services, self._context, product.id, self).exec()
        self._reload()

    def _open_barcode(self) -> None:
        product = self._selected()
        if product is None:
            return
        BarcodeDialog(self._services, self._context, product.id, self).exec()

    def _toggle_archived(self) -> None:
        product = self._selected()
        if product is None:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.set_active(
                self._context, product.id, not product.is_active
            ),
        )
        if ok:
            self._reload()
