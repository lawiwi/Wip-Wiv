"""Lista de valores con asa de arrastre (☰) y caneca (🗑) en cada fila."""

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QListWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
)

HANDLE_WIDTH = 38
TRASH_WIDTH = 46
ROW_HEIGHT = 34
ID_ROLE = Qt.ItemDataRole.UserRole


class ValueRowDelegate(QStyledItemDelegate):
    def __init__(self, parent=None, show_trash: bool = True) -> None:
        super().__init__(parent)
        self._show_trash = show_trash

    def sizeHint(self, option, index):  # noqa: N802 (nombre de Qt)
        return QSize(option.rect.width(), ROW_HEIGHT)

    def paint(self, painter, option, index) -> None:
        rect = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            painter.fillRect(rect, option.palette.highlight())

        text_option = QStyleOptionViewItem(option)
        text_option.rect = rect.adjusted(HANDLE_WIDTH, 0, -TRASH_WIDTH, 0)
        text_option.state &= ~QStyle.StateFlag.State_Selected
        text_option.state &= ~QStyle.StateFlag.State_HasFocus
        if selected:
            palette = QPalette(option.palette)
            palette.setColor(QPalette.ColorRole.Text, option.palette.highlightedText().color())
            text_option.palette = palette
        super().paint(painter, text_option, index)

        painter.save()
        palette = option.palette
        painter.setPen(palette.highlightedText().color() if selected else palette.text().color())
        handle = QRect(rect.left(), rect.top(), HANDLE_WIDTH, rect.height())
        painter.drawText(handle, Qt.AlignmentFlag.AlignCenter, "☰")
        if self._show_trash:
            trash = QRect(rect.right() - TRASH_WIDTH, rect.top(), TRASH_WIDTH, rect.height())
            painter.drawText(trash, Qt.AlignmentFlag.AlignCenter, "🗑")
        painter.restore()


class ValueListWidget(QListWidget):
    """Arrastra una fila para reordenar; el clic en la caneca pide eliminar esa fila."""

    delete_requested = Signal(int)  # número de fila
    order_changed = Signal()

    def __init__(self, can_delete: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._can_delete = can_delete
        self._pressed_trash_row = -1
        self.setItemDelegate(ValueRowDelegate(self, show_trash=can_delete))
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.set_reorder_enabled(True)
        self.model().rowsMoved.connect(lambda *_args: self.order_changed.emit())

    def set_reorder_enabled(self, enabled: bool) -> None:
        self.setDragEnabled(enabled)
        mode = (
            QAbstractItemView.DragDropMode.InternalMove
            if enabled
            else QAbstractItemView.DragDropMode.NoDragDrop
        )
        self.setDragDropMode(mode)
        self.setToolTip("Arrastra la fila para cambiar el orden (☰)" if enabled else "")

    def item_ids(self) -> list[str]:
        return [self.item(row).data(ID_ROLE) for row in range(self.count())]

    def _trash_row_at(self, position) -> int:
        if not self._can_delete:
            return -1
        item = self.itemAt(position)
        if item is None:
            return -1
        rect = self.visualItemRect(item)
        return self.row(item) if position.x() >= rect.right() - TRASH_WIDTH else -1

    def mousePressEvent(self, event) -> None:  # noqa: N802 (nombre de Qt)
        self._pressed_trash_row = self._trash_row_at(event.position().toPoint())
        if self._pressed_trash_row >= 0:
            event.accept()  # no iniciar un arrastre desde la caneca
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (nombre de Qt)
        if self._pressed_trash_row >= 0:
            pressed, self._pressed_trash_row = self._pressed_trash_row, -1
            if self._trash_row_at(event.position().toPoint()) == pressed:
                self.setCurrentRow(pressed)
                self.delete_requested.emit(pressed)
            event.accept()
            return
        super().mouseReleaseEvent(event)
