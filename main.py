
import sys

from PySide6.QtWidgets import (
    QApplication,
    QMessageBox
)

from app.core.database import init_db
from app.ui.main_window import MainWindow


def main():

    app = QApplication(sys.argv)

    # Inicializar la base de datos
    try:
        init_db()

    except Exception as error:
        QMessageBox.critical(
            None,
            "Error de base de datos",
            f"No se pudo iniciar la base de datos:\n{error}"
        )
        return 1

    # Crear ventana principal
    window = MainWindow()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
