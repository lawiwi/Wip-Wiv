"""Consultas de catálogos, propiedades y plantillas. Sin lógica de negocio."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.catalog import Attribute, Catalog, CatalogValue, ProductTemplate


def count_catalogs(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Catalog)) or 0


def get_catalog(session: Session, catalog_id: str) -> Catalog | None:
    return session.get(Catalog, catalog_id)


def get_catalog_by_code(session: Session, code: str) -> Catalog | None:
    return session.scalar(select(Catalog).where(Catalog.code == code))


def list_catalogs(session: Session) -> list[Catalog]:
    statement = select(Catalog).where(Catalog.is_active.is_(True)).order_by(Catalog.name)
    return list(session.scalars(statement))


def get_value(session: Session, value_id: str) -> CatalogValue | None:
    return session.get(CatalogValue, value_id)


def get_value_by_normalized(
    session: Session, catalog_id: str, normalized: str
) -> CatalogValue | None:
    statement = select(CatalogValue).where(
        CatalogValue.catalog_id == catalog_id, CatalogValue.value_normalized == normalized
    )
    return session.scalar(statement)


def list_values(
    session: Session, catalog_id: str, include_inactive: bool = False
) -> list[CatalogValue]:
    statement = select(CatalogValue).where(CatalogValue.catalog_id == catalog_id)
    if not include_inactive:
        statement = statement.where(CatalogValue.is_active.is_(True))
    return list(session.scalars(statement.order_by(CatalogValue.sort_order, CatalogValue.value)))


def next_sort_order(session: Session, catalog_id: str) -> int:
    highest = session.scalar(
        select(func.max(CatalogValue.sort_order)).where(CatalogValue.catalog_id == catalog_id)
    )
    return 0 if highest is None else highest + 1


def get_attribute(session: Session, attribute_id: str) -> Attribute | None:
    return session.get(Attribute, attribute_id)


def get_attribute_by_code(session: Session, code: str) -> Attribute | None:
    return session.scalar(select(Attribute).where(Attribute.code == code))


def list_attributes(session: Session) -> list[Attribute]:
    statement = select(Attribute).where(Attribute.is_active.is_(True)).order_by(Attribute.name)
    return list(session.scalars(statement))


def get_template(session: Session, template_id: str) -> ProductTemplate | None:
    return session.get(ProductTemplate, template_id)


def get_template_by_normalized_name(session: Session, normalized: str) -> ProductTemplate | None:
    return session.scalar(
        select(ProductTemplate).where(ProductTemplate.name_normalized == normalized)
    )


def list_templates(session: Session, include_inactive: bool = False) -> list[ProductTemplate]:
    statement = select(ProductTemplate)
    if not include_inactive:
        statement = statement.where(ProductTemplate.is_active.is_(True))
    return list(session.scalars(statement.order_by(ProductTemplate.name)))
