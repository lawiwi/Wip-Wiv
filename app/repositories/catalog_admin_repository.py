"""Consultas para el mantenimiento de catálogos: orden, uso y reemplazo de valores."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.catalog import Attribute, CatalogValue
from app.domain.products import (
    Product,
    ProductAttributeValue,
    ProductVariant,
    VariantAttributeValue,
)


def list_values_ordered(
    session: Session, catalog_id: str, include_inactive: bool = False
) -> list[CatalogValue]:
    """Primero los fijados, luego por orden y nombre."""
    statement = select(CatalogValue).where(CatalogValue.catalog_id == catalog_id)
    if not include_inactive:
        statement = statement.where(CatalogValue.is_active.is_(True))
    statement = statement.order_by(
        CatalogValue.is_pinned.desc(), CatalogValue.sort_order, CatalogValue.value
    )
    return list(session.scalars(statement))


def variant_usage(session: Session, value_id: str) -> list[tuple[Product, int]]:
    """Productos con variantes que usan el valor, y cuántas variantes son."""
    statement = (
        select(Product, func.count(ProductVariant.id))
        .join(ProductVariant, ProductVariant.product_id == Product.id)
        .join(VariantAttributeValue, VariantAttributeValue.variant_id == ProductVariant.id)
        .where(VariantAttributeValue.catalog_value_id == value_id)
        .group_by(Product.id)
        .order_by(Product.name)
    )
    return [(product, count) for product, count in session.execute(statement)]


def info_usage(session: Session, value_id: str) -> list[Product]:
    statement = (
        select(Product)
        .join(ProductAttributeValue, ProductAttributeValue.product_id == Product.id)
        .where(ProductAttributeValue.catalog_value_id == value_id)
        .order_by(Product.name)
    )
    return list(session.scalars(statement))


def brand_usage(session: Session, value_id: str) -> list[Product]:
    statement = select(Product).where(Product.brand_value_id == value_id).order_by(Product.name)
    return list(session.scalars(statement))


def variant_rows_with_value(session: Session, value_id: str) -> list[VariantAttributeValue]:
    statement = select(VariantAttributeValue).where(
        VariantAttributeValue.catalog_value_id == value_id
    )
    return list(session.scalars(statement))


def info_rows_with_value(session: Session, value_id: str) -> list[ProductAttributeValue]:
    statement = select(ProductAttributeValue).where(
        ProductAttributeValue.catalog_value_id == value_id
    )
    return list(session.scalars(statement))


def list_catalog_attributes(session: Session) -> list[Attribute]:
    """Propiedades cuyo valor sale de un catálogo: pueden usarse como tipo de variante."""
    statement = (
        select(Attribute)
        .where(Attribute.data_type == "catalog", Attribute.is_active.is_(True))
        .order_by(Attribute.name)
    )
    return list(session.scalars(statement))
