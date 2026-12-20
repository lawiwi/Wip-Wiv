
from pathlib import Path
import os

from sqlalchemy import create_engine, String, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.engine import URL


# Ubicación persistente de los datos
APP_DATA = Path(os.getenv("LOCALAPPDATA", Path.home()))

DATA_DIR = APP_DATA / "InventarioPOS"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "inventario.db"


# Base de los modelos de SQLAlchemy
class Base(DeclarativeBase):
    pass


# Tabla temporal para comprobar que la base funciona
class SystemCheck(Base):
    __tablename__ = "system_check"

    id: Mapped[int] = mapped_column(primary_key=True)
    message: Mapped[str] = mapped_column(
        String(100),
        default="Base de datos funcionando"
    )


# Crear conexión
database_url = URL.create(
    "sqlite",
    database=str(DB_PATH)
)

engine = create_engine(
    database_url,
    echo=False
)


def init_db():
    # Crear las tablas definidas
    Base.metadata.create_all(engine)

    # Comprobar la conexión
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    print(f"Base de datos lista: {DB_PATH}")
