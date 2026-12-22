"""Preparación de la base al iniciar la aplicación."""

from app.services.container import Services


def prepare_database(services: Services) -> None:
    """Deja lista la base: permisos, roles y catálogos iniciales (solo crea lo que falte)."""
    services.bootstrap.sync_catalog()
    services.catalogs.seed_defaults()
