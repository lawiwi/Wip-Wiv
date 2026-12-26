"""Formulario para crear o editar un producto."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.services.container import Services
from app.services.session import SessionContext
from app.services.template_service import TemplateAttributeInfo
from app.ui.common import guarded, ok_cancel

MAX_MONEY = 100_000_000
NEW_TYPE_OPTION = "＋ Crear un tipo nuevo…"


def _money_box() -> QSpinBox:
    box = QSpinBox()
    box.setRange(0, MAX_MONEY)
    box.setGroupSeparatorShown(True)
    box.setPrefix("$ ")
    box.setSingleStep(1000)
    return box


class ProductFormDialog(QDialog):
    def __init__(
        self,
        services: Services,
        context: SessionContext,
        product_id: str | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._context = context
        self._product_id = product_id
        self.product_id: str | None = product_id  # al crear, queda con el id del nuevo producto
        self._detail = services.products.get_product(context, product_id) if product_id else None
        self._show_cost = context.has("reports.costs.view")
        self._extra_widgets: dict[str, QWidget] = {}
        self._extra_types: list[tuple[str, str]] = []  # (id de la propiedad, nombre)
        self._templates = {
            t.id: t
            for t in services.templates.list_templates(
                context, include_inactive=product_id is not None
            )
        }
        self._brand_catalog_id = next(
            (c.id for c in services.catalogs.list_catalogs(context) if c.code == "marca"), None
        )

        self.setWindowTitle("Editar producto" if product_id else "Nuevo producto")
        self.setMinimumWidth(580)

        self._name = QLineEdit()
        self._template = QComboBox()
        for template in self._templates.values():
            self._template.addItem(template.name, template.id)
        self._brand = QComboBox()
        new_brand = QPushButton("Nueva marca")
        new_brand.setEnabled(self._brand_catalog_id is not None and context.has("products.edit"))
        new_brand.clicked.connect(self._add_brand)
        self._reference = QLineEdit()
        self._description = QPlainTextEdit()
        self._description.setMaximumHeight(70)
        self._price = _money_box()
        self._cost = _money_box()
        self._extra_form = QFormLayout()

        brand_row = QHBoxLayout()
        brand_row.addWidget(self._brand, 1)
        brand_row.addWidget(new_brand)

        form = QFormLayout()
        form.addRow("Nombre", self._name)
        form.addRow("Plantilla", self._template)
        if product_id is None:
            form.addRow("Variantes", self._build_variant_types_row())
        form.addRow("Marca", brand_row)
        form.addRow("Referencia del proveedor", self._reference)
        form.addRow("Descripción", self._description)
        form.addRow("Precio de venta", self._price)
        if self._show_cost:
            form.addRow("Costo", self._cost)

        buttons = ok_cancel("Guardar")
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("<b>Otras propiedades</b>"))
        layout.addLayout(self._extra_form)
        layout.addWidget(buttons)

        self._load_brands(self._detail.brand_value_id if self._detail else None)
        if self._detail is not None:
            self._prefill(self._detail)
        self._rebuild_extra_fields()
        self._template.currentIndexChanged.connect(self._on_template_changed)
        if product_id is None:
            self._refresh_variant_types_label()

    # ---------- tipos de variante adicionales (solo al crear) ----------

    def _build_variant_types_row(self) -> QWidget:
        self._types_label = QLabel()
        self._types_label.setWordWrap(True)
        add = QPushButton("＋ Agregar otro tipo de variante")
        add.setEnabled(self._context.has("products.create"))
        add.clicked.connect(self._add_variant_type)
        clear = QPushButton("Quitar")
        clear.clicked.connect(self._clear_variant_types)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self._types_label, 1)
        row.addWidget(add)
        row.addWidget(clear)
        container = QWidget()
        container.setLayout(row)
        return container

    def _refresh_variant_types_label(self) -> None:
        template = self._templates.get(self._template.currentData())
        fixed = [a.name for a in template.attributes if a.is_variant_axis] if template else []
        extras = [f"{name} (adicional)" for _, name in self._extra_types]
        self._types_label.setText(" · ".join(fixed + extras) or "Sin variantes")

    def _add_variant_type(self) -> None:
        template = self._templates.get(self._template.currentData())
        if template is None:
            return
        taken = {a.attribute_id for a in template.attributes if a.is_variant_axis}
        taken |= {attribute_id for attribute_id, _ in self._extra_types}
        types = [
            t
            for t in self._services.catalog_admin.list_variant_types(self._context)
            if t.attribute_id not in taken
        ]
        names = [t.name for t in types] + [NEW_TYPE_OPTION]
        choice, accepted = QInputDialog.getItem(
            self,
            "Otro tipo de variante",
            "Elige un tipo ya creado (por ejemplo Material) o crea uno nuevo:",
            names,
            0,
            False,
        )
        if not accepted:
            return

        if choice == NEW_TYPE_OPTION:
            text, accepted = QInputDialog.getText(
                self, "Nuevo tipo de variante", "Nombre (por ejemplo: Diseño, Capacidad):"
            )
            if not accepted:
                return
            ok, attribute_id = guarded(
                self,
                lambda: self._services.catalog_admin.create_variant_type(self._context, text),
            )
            if not ok:
                return
            self._extra_types.append((attribute_id, text.strip()))
        else:
            selected = next(t for t in types if t.name == choice)
            self._extra_types.append((selected.attribute_id, selected.name))
        self._refresh_variant_types_label()
        self._rebuild_extra_fields(keep_values=True)

    def _clear_variant_types(self) -> None:
        self._extra_types.clear()
        self._refresh_variant_types_label()
        self._rebuild_extra_fields(keep_values=True)

    def _on_template_changed(self) -> None:
        if self._product_id is None:
            self._extra_types.clear()
            self._refresh_variant_types_label()
        self._rebuild_extra_fields()

    # ---------- carga ----------

    def _prefill(self, detail) -> None:
        self._name.setText(detail.name)
        index = self._template.findData(detail.template_id)
        if index >= 0:
            self._template.setCurrentIndex(index)
        self._template.setEnabled(False)  # la plantilla no se cambia al editar
        self._reference.setText(detail.reference or "")
        self._description.setPlainText(detail.description or "")
        self._price.setValue(detail.price)
        if self._show_cost and detail.cost is not None:
            self._cost.setValue(detail.cost)

    def _load_brands(self, select_id: str | None) -> None:
        self._brand.clear()
        self._brand.addItem("— Sin marca —", None)
        if self._brand_catalog_id is None:
            return
        values = self._services.catalog_admin.list_values(self._context, self._brand_catalog_id)
        for value in values:
            self._brand.addItem(value.value, value.id)
        index = self._brand.findData(select_id) if select_id else 0
        self._brand.setCurrentIndex(max(index, 0))

    def _add_brand(self) -> None:
        text, accepted = QInputDialog.getText(self, "Nueva marca", "Nombre de la marca:")
        if not accepted or not self._brand_catalog_id:
            return
        ok, result = guarded(
            self,
            lambda: self._services.catalogs.add_value(self._context, self._brand_catalog_id, text),
        )
        if ok:
            self._load_brands(result.id)

    # ---------- propiedades informativas ----------

    def _rebuild_extra_fields(self, keep_values: bool = False) -> None:
        saved = self._collect_extra_values() if keep_values else {}
        while self._extra_form.rowCount():
            self._extra_form.removeRow(0)
        self._extra_widgets.clear()

        template = self._templates.get(self._template.currentData())
        if template is None:
            return
        promoted = {attribute_id for attribute_id, _ in self._extra_types}
        raw_values = self._detail.raw_attribute_values if self._detail else {}
        for attribute in template.attributes:
            # Lo que es variante (o pasó a serlo) no se llena aquí
            if attribute.is_variant_axis or attribute.attribute_id in promoted:
                continue
            widget = self._make_field(attribute)
            initial = saved.get(attribute.attribute_id, raw_values.get(attribute.attribute_id, ""))
            self._set_field_value(widget, initial)
            label = attribute.name + (" *" if attribute.is_required else "")

            is_catalog = attribute.data_type == "catalog" and attribute.catalog_id
            if is_catalog and isinstance(widget, QComboBox):
                add_value = QPushButton("＋")
                add_value.setMaximumWidth(36)
                add_value.setToolTip(f"Agregar un valor nuevo a {attribute.name}")
                add_value.setEnabled(self._context.has("products.edit"))
                add_value.clicked.connect(
                    lambda _checked=False, a=attribute, w=widget: self._add_catalog_value(a, w)
                )
                row = QHBoxLayout()
                row.addWidget(widget, 1)
                row.addWidget(add_value)
                self._extra_form.addRow(label, row)
            else:
                self._extra_form.addRow(label, widget)
            self._extra_widgets[attribute.attribute_id] = widget

    def _fill_catalog_combo(
        self, combo: QComboBox, catalog_id: str, select_id: str | None = None
    ) -> None:
        combo.clear()
        combo.addItem("— Sin dato —", "")
        for value in self._services.catalog_admin.list_values(self._context, catalog_id):
            combo.addItem(value.value, value.id)
        if select_id:
            index = combo.findData(select_id)
            if index >= 0:
                combo.setCurrentIndex(index)

    def _make_field(self, attribute: TemplateAttributeInfo) -> QWidget:
        if attribute.data_type == "catalog" and attribute.catalog_id:
            combo = QComboBox()
            self._fill_catalog_combo(combo, attribute.catalog_id)
            return combo
        if attribute.data_type == "bool":
            combo = QComboBox()
            combo.addItem("— Sin dato —", "")
            combo.addItem("Sí", "si")
            combo.addItem("No", "no")
            return combo
        field = QLineEdit()
        if attribute.data_type == "date":
            field.setPlaceholderText("AAAA-MM-DD")
        return field

    def _add_catalog_value(self, attribute: TemplateAttributeInfo, combo: QComboBox) -> None:
        text, accepted = QInputDialog.getText(
            self, f"Nuevo valor de {attribute.name}", f"Nuevo valor de {attribute.name}:"
        )
        if not accepted:
            return
        ok, result = guarded(
            self,
            lambda: self._services.catalogs.add_value(self._context, attribute.catalog_id, text),
        )
        if ok:
            self._fill_catalog_combo(combo, attribute.catalog_id, result.id)

    @staticmethod
    def _set_field_value(widget: QWidget, raw: str) -> None:
        if isinstance(widget, QComboBox):
            raw = {"true": "si", "false": "no"}.get(raw, raw)
            index = widget.findData(raw)
            if index >= 0:
                widget.setCurrentIndex(index)
        elif isinstance(widget, QLineEdit):
            widget.setText(raw)

    def _collect_extra_values(self) -> dict[str, str]:
        values: dict[str, str] = {}
        for attribute_id, widget in self._extra_widgets.items():
            if isinstance(widget, QComboBox):
                values[attribute_id] = widget.currentData() or ""
            elif isinstance(widget, QLineEdit):
                values[attribute_id] = widget.text()
        return values

    # ---------- guardar ----------

    def _submit(self) -> None:
        products = self._services.products
        extra = self._collect_extra_values()
        brand_id = self._brand.currentData()

        if self._product_id is None:
            template_id = self._template.currentData()
            if template_id is None:
                QMessageBox.warning(self, "Producto", "Elige una plantilla.")
                return
            if self._extra_types:
                ok, derived = guarded(
                    self,
                    lambda: self._services.catalog_admin.template_with_extras(
                        self._context, template_id, [a for a, _ in self._extra_types]
                    ),
                )
                if not ok:
                    return
                template_id = derived
            ok, result = guarded(
                self,
                lambda: products.create_product(
                    self._context,
                    name=self._name.text(),
                    template_id=template_id,
                    brand_value_id=brand_id,
                    reference=self._reference.text(),
                    description=self._description.toPlainText(),
                    price=self._price.value(),
                    cost=self._cost.value() if self._show_cost else 0,
                    attribute_values=extra,
                ),
            )
            if ok:
                self.product_id = result
                self.accept()
            return

        ok, _ = guarded(
            self,
            lambda: products.update_product(
                self._context,
                self._product_id,
                name=self._name.text(),
                price=self._price.value(),
                brand_value_id=brand_id,
                reference=self._reference.text(),
                description=self._description.toPlainText(),
                cost=self._cost.value() if self._show_cost else None,
                attribute_values=extra,
            ),
        )
        if ok:
            self.accept()
