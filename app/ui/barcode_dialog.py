"""Código de barras del producto: imagen para imprimir y códigos adicionales del fabricante."""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QFont, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from app.infrastructure.barcodes import barcode_svg
from app.services.container import Services
from app.services.session import SessionContext
from app.ui.common import guarded


def render_barcode_image(value: str, caption: str, width: int = 520) -> QImage:
    """Imagen del código con un texto debajo (código y nombre del producto)."""
    renderer = QSvgRenderer(QByteArray(barcode_svg(value)))
    size = renderer.defaultSize()
    bars_height = max(1, round(width * size.height() / max(size.width(), 1)))
    caption_height = 76

    image = QImage(width, bars_height + caption_height, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, width, bars_height))
    painter.setPen(Qt.GlobalColor.black)
    font = QFont()
    font.setPointSize(13)
    painter.setFont(font)
    painter.drawText(
        QRectF(0, bars_height, width, caption_height),
        int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap),
        caption,
    )
    painter.end()
    return image


class BarcodeDialog(QDialog):
    def __init__(
        self, services: Services, context: SessionContext, product_id: str, parent=None
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._context = context
        self._product_id = product_id
        self._can_edit = context.has("products.edit")
        detail = services.products.get_product(context, product_id)
        self.setWindowTitle(f"Código de barras · {detail.code}")
        self.setMinimumWidth(620)

        self._image = render_barcode_image(detail.code, f"{detail.code}\n{detail.name}")
        preview = QLabel()
        preview.setPixmap(QPixmap.fromImage(self._image))
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)

        info = QLabel(
            "Este código identifica al producto completo. Al venderlo, el sistema muestra "
            "sus variantes (talla y color) para elegir la que se vendió."
        )
        info.setWordWrap(True)

        self._extra = QListWidget()
        self._extra.setMaximumHeight(110)

        save = QPushButton("Guardar imagen (PNG)")
        save.clicked.connect(self._save_image)
        add = QPushButton("Agregar código del fabricante")
        add.setEnabled(self._can_edit)
        add.clicked.connect(self._add_barcode)
        remove = QPushButton("Quitar código")
        remove.setEnabled(self._can_edit)
        remove.clicked.connect(self._remove_barcode)
        close = QPushButton("Cerrar")
        close.clicked.connect(self.accept)

        buttons = QHBoxLayout()
        for button in (save, add, remove):
            buttons.addWidget(button)
        buttons.addStretch()
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(preview)
        layout.addWidget(info)
        layout.addWidget(QLabel("<b>Códigos adicionales (por ejemplo, del fabricante)</b>"))
        layout.addWidget(self._extra)
        layout.addLayout(buttons)

        self._reload_extra()

    def _reload_extra(self) -> None:
        detail = self._services.products.get_product(self._context, self._product_id)
        self._extra.clear()
        self._extra.addItems(list(detail.barcodes))

    def _save_image(self) -> None:
        detail = self._services.products.get_product(self._context, self._product_id)
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar imagen", f"{detail.code}.png", "Imagen PNG (*.png)"
        )
        if path and not self._image.save(path):
            QMessageBox.warning(self, "Código de barras", "No se pudo guardar la imagen.")

    def _add_barcode(self) -> None:
        text, accepted = QInputDialog.getText(
            self, "Código del fabricante", "Escanea o escribe el código:"
        )
        if not accepted:
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.add_barcode(self._context, self._product_id, text),
        )
        if ok:
            self._reload_extra()

    def _remove_barcode(self) -> None:
        item = self._extra.currentItem()
        if item is None:
            QMessageBox.information(self, "Código de barras", "Selecciona un código de la lista.")
            return
        ok, _ = guarded(
            self,
            lambda: self._services.products.remove_barcode(self._context, item.text()),
        )
        if ok:
            self._reload_extra()
