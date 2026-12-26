"""Entrada rápida: escribe o pega la lista del lote («3 negros L») y se crean las variantes."""

from PySide6.QtCore import QTimer
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.services.container import Services
from app.services.quick_entry_service import QuickEntryPreview
from app.services.session import SessionContext
from app.ui.common import guarded, make_table

PLACEHOLDER = (
    "Una línea por variante: cantidad, color y talla en cualquier orden. Ejemplos:\n"
    "3 negros L\n1 negro XL\n2 azul M\n2 talla 36 color beige\n3 negra talla única"
)
PROBLEM_BACKGROUND = QColor("#fde8e8")
NEW_BACKGROUND = QColor("#fff6d6")
TEXT_COLOR = QColor("#222222")


class QuickEntryDialog(QDialog):
    def __init__(
        self, services: Services, context: SessionContext, product_id: str, parent=None
    ) -> None:
        super().__init__(parent)
        self._services = services
        self._context = context
        self._product_id = product_id
        self._preview: QuickEntryPreview | None = None
        detail = services.products.get_product(context, product_id)
        self._axes = list(services.quick_entry.preview(context, product_id, "").axes)

        self.setWindowTitle(f"Entrada rápida · {detail.code}")
        self.resize(960, 740)

        title = QLabel(f"<b>{detail.code}</b> · {detail.name}")
        title.setStyleSheet("font-size: 18px;")

        self._expected = QSpinBox()
        self._expected.setRange(0, 9999)
        self._expected.setSpecialValueText("Sin total")
        self._expected.valueChanged.connect(lambda _value: self._update_progress())
        half = QPushButton("Media docena (6)")
        half.clicked.connect(lambda _checked=False: self._expected.setValue(6))
        dozen = QPushButton("Docena (12)")
        dozen.clicked.connect(lambda _checked=False: self._expected.setValue(12))
        self._progress = QLabel("")
        self._progress.setStyleSheet("font-weight: bold;")

        control = QHBoxLayout()
        control.addWidget(QLabel("Total esperado del lote:"))
        control.addWidget(self._expected)
        control.addWidget(half)
        control.addWidget(dozen)
        control.addStretch()
        control.addWidget(self._progress)

        self._text = QPlainTextEdit()
        self._text.setPlaceholderText(PLACEHOLDER)
        self._text.setMinimumHeight(170)
        self._table = make_table(["Cant."] + [name for _, name in self._axes] + ["Estado"])
        self._new_label = QLabel("")
        self._new_label.setWordWrap(True)
        note = QLabel(
            "Por ahora se crean las variantes. Las cantidades se registrarán como "
            "existencias en la Entrega 4."
        )
        note.setWordWrap(True)

        self._create = QPushButton("Crear variantes")
        self._create.setEnabled(False)
        self._create.clicked.connect(self._apply)
        close = QPushButton("Cerrar")
        close.clicked.connect(self.reject)
        buttons = QHBoxLayout()
        buttons.addWidget(self._create)
        buttons.addStretch()
        buttons.addWidget(close)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addLayout(control)
        layout.addWidget(self._text)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._new_label)
        layout.addWidget(note)
        layout.addLayout(buttons)

        # Espera un momento tras la última tecla antes de revisar el texto.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(300)
        self._timer.timeout.connect(self._refresh)
        self._text.textChanged.connect(self._timer.start)
        self._text.setFocus()
        self._update_progress()

    # ---------- vista previa ----------

    def _refresh(self) -> None:
        text = self._text.toPlainText()
        if not text.strip():
            self._preview = None
            self._table.setRowCount(0)
            self._new_label.setText("")
            self._create.setEnabled(False)
            self._update_progress()
            return
        ok, preview = guarded(
            self,
            lambda: self._services.quick_entry.preview(self._context, self._product_id, text),
        )
        if not ok:
            return
        self._preview = preview
        self._fill(preview)
        self._create.setEnabled(preview.valid and self._context.has("products.edit"))
        if preview.new_values:
            names = ", ".join(f"{axis}: {value}" for axis, value in preview.new_values)
            self._new_label.setText(f"✚ Se crearán valores nuevos en los catálogos → {names}")
        else:
            self._new_label.setText("")
        self._update_progress()

    def _fill(self, preview: QuickEntryPreview) -> None:
        self._table.setRowCount(len(preview.lines))
        for row, line in enumerate(preview.lines):
            by_axis = {a.attribute_id: a for a in line.assignments}
            cells = [str(line.quantity) if line.quantity is not None else "—"]
            for axis_id, _name in self._axes:
                assignment = by_axis.get(axis_id)
                if assignment is None:
                    cells.append("—")
                else:
                    cells.append(assignment.text + (" ✚" if assignment.value_id is None else ""))
            cells.append("✓" if line.ok else line.problem or "")

            has_new = any(a.value_id is None for a in line.assignments)
            for column, value in enumerate(cells):
                item = QTableWidgetItem(value)
                if not line.ok:
                    item.setBackground(QBrush(PROBLEM_BACKGROUND))
                    item.setForeground(QBrush(TEXT_COLOR))
                elif has_new:
                    item.setBackground(QBrush(NEW_BACKGROUND))
                    item.setForeground(QBrush(TEXT_COLOR))
                self._table.setItem(row, column, item)

    def _update_progress(self) -> None:
        registered = self._preview.total_quantity if self._preview else 0
        expected = self._expected.value()
        if expected == 0:
            self._progress.setText(f"Registrado: {registered}")
            self._progress.setStyleSheet("font-weight: bold;")
        elif registered == expected:
            self._progress.setText(f"✓ Completo: {registered} de {expected}")
            self._progress.setStyleSheet("font-weight: bold; color: #1b7f3b;")
        elif registered < expected:
            self._progress.setText(
                f"Registrado {registered} de {expected} (faltan {expected - registered})"
            )
            self._progress.setStyleSheet("font-weight: bold; color: #b26a00;")
        else:
            self._progress.setText(
                f"Registrado {registered} de {expected} (sobran {registered - expected})"
            )
            self._progress.setStyleSheet("font-weight: bold; color: #b3261e;")

    # ---------- crear ----------

    def _apply(self) -> None:
        ok, result = guarded(
            self,
            lambda: self._services.quick_entry.apply(
                self._context, self._product_id, self._text.toPlainText()
            ),
        )
        if not ok:
            return
        QMessageBox.information(
            self,
            "Entrada rápida",
            f"Variantes nuevas: {result.created}\n"
            f"Ya existían: {result.existing}\n"
            f"Valores nuevos en catálogos: {result.new_values}\n"
            f"Unidades en la lista: {result.total_quantity} "
            "(se registrarán como existencias en la Entrega 4).",
        )
        self.accept()
