"""Buscador de productos: color, talla, marca, precio o código de barras."""

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout

from app.infrastructure.utils import format_cop
from app.services.product_service import ProductService
from app.services.session import SessionContext
from app.ui.common import fill_table, make_table

HINT = (
    "Escribe lo que busca el cliente. Ejemplos:  negro 35  ·  tenis beige <300k  ·  "
    "45k  ·  30k-50k  ·  código de barras"
)


class SearchDialog(QDialog):
    def __init__(self, products: ProductService, context: SessionContext, parent=None) -> None:
        super().__init__(parent)
        self._products = products
        self._context = context
        self.setWindowTitle("Buscar productos")
        self.resize(1040, 600)

        self._input = QLineEdit()
        self._input.setPlaceholderText("Ej: negro 35")
        self._input.setClearButtonEnabled(True)
        self._input.setStyleSheet("font-size: 20px; padding: 6px;")
        hint = QLabel(HINT)
        hint.setWordWrap(True)
        self._count = QLabel("")
        self._table = make_table(["SKU", "Producto", "Marca", "Variante", "Precio", "Existencias"])

        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addWidget(self._input)
        layout.addWidget(hint)
        layout.addWidget(self._count)
        layout.addWidget(self._table, 1)
        layout.addWidget(close)

        # Espera un momento tras la última tecla para no consultar en cada letra.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._run)
        self._input.textChanged.connect(lambda _text: self._timer.start())
        self._input.returnPressed.connect(self._run)
        self._input.setFocus()

    def _run(self) -> None:
        text = self._input.text().strip()
        if not text:
            fill_table(self._table, [])
            self._count.setText("")
            return
        results = self._products.search(self._context, text)
        fill_table(
            self._table,
            [
                (
                    r.sku,
                    r.product_name,
                    r.brand or "—",
                    r.label or "Única",
                    format_cop(r.price),
                    str(r.stock) if r.stock is not None else "—",  # se llena con el inventario
                )
                for r in results
            ],
        )
        self._count.setText(f"{len(results)} resultado(s)" if results else "Sin resultados")
