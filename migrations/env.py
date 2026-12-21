"""Entorno de Alembic: usa la configuración de Wip-Wiv y modo batch para SQLite."""

from logging.config import fileConfig

from alembic import context

from app.domain import security  # noqa: F401  (registra los modelos)
from app.infrastructure import health_check  # noqa: F401  (registra los modelos)
from app.infrastructure.config import get_settings
from app.infrastructure.database import Base, create_db_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings = get_settings()
    settings.ensure_directories()
    engine = create_db_engine(settings.db_path)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
