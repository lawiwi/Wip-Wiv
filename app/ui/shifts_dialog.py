"""Consulta de turnos: horas trabajadas y llegadas tarde (para el propietario)."""

from datetime import datetime

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from app.services.errors import ServiceError
from app.services.session import SessionContext
from app.services.shift_service import ShiftService, summarize_by_user

END_LABELS = {
    "logout": "Cierre de sesión",
    "app_closed": "Cerró la aplicación",
    "auto_closed": "Cierre automático",
}


def _minutes_text(minutes: int) -> str:
    return f"{minutes // 60} h {minutes % 60:02d} min"


def _datetime_text(value: datetime | None) -> str:
    return value.strftime("%d/%m/%Y %H:%M") if value else "—"


def _make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def _fill(table: QTableWidget, rows: list[tuple[str, ...]]) -> None:
    table.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            table.setItem(row, column, QTableWidgetItem(value))


class ShiftsDialog(QDialog):
    def __init__(self, shifts: ShiftService, context: SessionContext, parent=None) -> None:
        super().__init__(parent)
        self._shifts = shifts
        self._context = context
        self.setWindowTitle("Turnos y horas trabajadas")
        self.resize(980, 620)

        today = QDate.currentDate()
        self._from = QDateEdit(QDate(today.year(), today.month(), 1))
        self._to = QDateEdit(today)
        for edit in (self._from, self._to):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("dd/MM/yyyy")

        query_button = QPushButton("Consultar")
        query_button.clicked.connect(self._refresh)

        filters = QHBoxLayout()
        filters.addWidget(QLabel("Desde"))
        filters.addWidget(self._from)
        filters.addWidget(QLabel("Hasta"))
        filters.addWidget(self._to)
        filters.addWidget(query_button)
        filters.addStretch()

        self._summary = _make_table(
            ["Empleado", "Turnos", "Horas trabajadas", "Llegadas tarde", "Minutos de retraso"]
        )
        self._detail = _make_table(
            ["Empleado", "Ubicación", "Entrada", "Salida", "Duración", "Retraso (min)", "Cierre"]
        )

        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(QLabel("<b>Resumen por empleado</b>"))
        layout.addWidget(self._summary)
        layout.addWidget(QLabel("<b>Detalle de turnos</b>"))
        layout.addWidget(self._detail)

        self._refresh()

    def _refresh(self) -> None:
        try:
            shifts = self._shifts.list_shifts(
                self._context,
                self._from.date().toPython(),
                self._to.date().toPython(),
            )
        except ServiceError as exc:
            QMessageBox.warning(self, "Turnos", str(exc))
            return

        _fill(
            self._summary,
            [
                (
                    f"{s.full_name} ({s.username})",
                    str(s.shifts_count),
                    _minutes_text(s.total_minutes),
                    str(s.late_count),
                    str(s.total_late_minutes),
                )
                for s in summarize_by_user(shifts)
            ],
        )
        _fill(
            self._detail,
            [
                (
                    f"{s.full_name} ({s.username})",
                    s.location_name,
                    _datetime_text(s.started_at),
                    _datetime_text(s.ended_at),
                    _minutes_text(s.duration_minutes) + (" (en curso)" if s.is_open else ""),
                    str(s.late_minutes) if s.late_minutes else "—",
                    "En curso" if s.is_open else END_LABELS.get(s.end_reason or "", "—"),
                )
                for s in shifts
            ],
        )
