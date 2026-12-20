
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QLabel,
    QVBoxLayout
)

from PySide6.QtCore import Qt


class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.setWindowTitle("InventarioPOS")
        self.resize(1000, 650)

        # Widget central
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Distribución
        layout = QVBoxLayout()
        central_widget.setLayout(layout)

        # Título
        title = QLabel("InventarioPOS")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("""
            font-size: 30px;
            font-weight: bold;
            color: #232A54;
        """)

        # Mensaje inicial
        subtitle = QLabel(
            "Sistema de inventario y ventas"
        )
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        status = QLabel(
            "Aplicación iniciada correctamente"
        )
        status.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Agregar elementos
        layout.addStretch()
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(status)
        layout.addStretch()
