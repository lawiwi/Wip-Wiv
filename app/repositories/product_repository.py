"""Consultas de productos, variantes, códigos de barras y búsqueda."""

from sqlalchemy import String, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.domain.catalog import CatalogValue, ProductTemplate
from app.domain.products import (
    Product,
    ProductAttributeValue,
    ProductBarcode,
    ProductVariant,
    VariantAttributeValue,
)


def get_product(session: Session, product_id: str) -> Product | None:
    return session.get(Product, product_id)


def get_product_by_code(session: Session, code: str) -> Product | None:
    return session.scalar(select(Product).where(Product.code == code))


def get_variant(session: Session, variant_id: str) -> ProductVariant | None:
    return session.get(ProductVariant, variant_id)


def get_variant_by_key(
    session: Session, product_id: str, combination_key: str
) -> ProductVariant | None:
    statement = select(ProductVariant).where(
        ProductVariant.product_id == product_id,
        ProductVariant.combination_key == combination_key,
    )
    return session.scalar(statement)


def sku_exists(session: Session, sku: str) -> bool:
    statement = select(func.count()).select_from(ProductVariant).where(ProductVariant.sku == sku)
    return (session.scalar(statement) or 0) > 0


def get_barcode(session: Session, barcode: str) -> ProductBarcode | None:
    statement = select(ProductBarcode).where(func.lower(ProductBarcode.barcode) == barcode.lower())
    return session.scalar(statement)


def variant_has_stock_records(session: Session, variant_id: str) -> bool:
    """¿La variante tiene o tuvo existencias registradas (positivas o negativas)?

    Todavía no existe el inventario (Entrega 4), así que siempre es False. Cuando exista,
    debe consultar los movimientos de inventario (y ventas) de la variante: mientras haya
    alguno, la variante no se puede eliminar.
    """
    return False


def list_products(session: Session, include_inactive: bool = False) -> list[Product]:
    statement = select(Product)
    if not include_inactive:
        statement = statement.where(Product.is_active.is_(True))
    return list(session.scalars(statement.order_by(Product.name)))


def _forms(token: str) -> set[str]:
    """Variantes de una palabra: plural/singular y femenino/masculino (negras -> negro)."""
    forms = {token}
    if len(token) > 3 and token.endswith("es"):
        forms.add(token[:-2])
    if len(token) > 3 and token.endswith("s"):
        forms.add(token[:-1])
    for form in list(forms):
        if len(form) > 3 and form.endswith("a"):
            forms.add(form[:-1] + "o")
    return forms


def search_variants(
    session: Session,
    tokens: list[str],
    limit: int,
    price_min: int | None = None,
    price_max: int | None = None,
) -> list[ProductVariant]:
    """Cada palabra debe coincidir con algo: nombre, marca, plantilla, código, color, talla,
    material u otra propiedad del producto.

    Las palabras de 1 o 2 caracteres (35, m, xl) solo se comparan con valores de color/talla
    para no coincidir con medio inventario. El precio es el de la variante o, si no tiene
    uno propio, el del producto. Un código de barras (o el código del producto) devuelve
    todas las variantes del producto: la variante se elige al vender.
    """
    brand = aliased(CatalogValue)
    property_value = aliased(CatalogValue)
    compact_name = func.replace(Product.name_normalized, " ", "", type_=String)
    compact_brand = func.replace(brand.value_normalized, " ", "", type_=String)
    effective_price = func.coalesce(ProductVariant.price, Product.price)

    statement = (
        select(ProductVariant)
        .join(Product, ProductVariant.product_id == Product.id)
        .join(ProductTemplate, Product.template_id == ProductTemplate.id)
        .outerjoin(brand, Product.brand_value_id == brand.id)
        .where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
    )
    if price_min is not None:
        statement = statement.where(effective_price >= price_min)
    if price_max is not None:
        statement = statement.where(effective_price <= price_max)

    for token in tokens:
        short_token = len(token) <= 2
        conditions = []
        for form in _forms(token):
            axis_matches = [CatalogValue.value_normalized == form]
            if len(form) >= 3 and not form.isdigit():
                axis_matches.append(CatalogValue.value_normalized.contains(form))
            conditions.append(
                exists().where(
                    VariantAttributeValue.variant_id == ProductVariant.id,
                    VariantAttributeValue.catalog_value_id == CatalogValue.id,
                    or_(*axis_matches),
                )
            )
            if short_token:
                continue
            conditions += [
                Product.name_normalized.contains(form),
                compact_name.contains(form),
                ProductTemplate.name_normalized.contains(form),
                brand.value_normalized.contains(form),
                compact_brand.contains(form),
            ]
            if len(form) >= 3:
                upper = form.upper()
                conditions += [
                    Product.code.startswith(upper),
                    ProductVariant.sku.startswith(upper),
                    func.upper(Product.reference).startswith(upper),
                    # Propiedades del producto (material, origen...): de catálogo o de texto
                    exists().where(
                        ProductAttributeValue.product_id == Product.id,
                        ProductAttributeValue.catalog_value_id == property_value.id,
                        property_value.value_normalized.contains(form),
                    ),
                    exists().where(
                        ProductAttributeValue.product_id == Product.id,
                        func.lower(ProductAttributeValue.value_text).contains(form),
                    ),
                ]
            if len(form) >= 4:
                conditions.append(
                    exists().where(
                        ProductBarcode.product_id == Product.id,
                        func.lower(ProductBarcode.barcode) == form,
                    )
                )
        statement = statement.where(or_(*conditions))

    statement = statement.order_by(Product.name, ProductVariant.sku).limit(limit)
    return list(session.scalars(statement))
