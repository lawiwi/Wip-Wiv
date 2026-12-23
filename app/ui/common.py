"""Piezas de interfaz compartidas por las pantallas."""

import re
from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialogButtonBox,
    QHeaderView,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from app.services.errors import ServiceError
from app.services.search_query import parse_amount


def ok_cancel(ok_text: str = "Guardar") -> QDialogButtonBox:
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText(ok_text)
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancelar")
    return buttons


def make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def fill_table(table: QTableWidget, rows: list[tuple[str, ...]]) -> None:
    table.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            table.setItem(row, column, QTableWidgetItem(value))


def guarded(parent: QWidget, action: Callable[[], Any]) -> tuple[bool, Any]:
    """Ejecuta una acción de servicio. Si una regla de negocio la rechaza, avisa y devuelve
    (False, None); si sale bien, devuelve (True, resultado)."""
    try:
        return True, action()
    except ServiceError as exc:
        QMessageBox.warning(parent, "No se pudo completar", str(exc))
        return False, None


def parse_pesos(text: str) -> int | None:
    """Acepta 45000, 45.000, $45.000, 45k. Vacío devuelve None."""
    cleaned = (text or "").strip().lower().replace(" ", "")
    if not cleaned:
        return None
    amount = parse_amount(cleaned)
    if amount is not None:
        return amount
    digits = re.sub(r"\D", "", cleaned)
    return int(digits) if digits else None
