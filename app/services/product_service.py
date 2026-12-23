"""Productos, variantes, códigos de barras y búsqueda."""

import itertools
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session, sessionmaker

from app.domain.catalog import Attribute, CatalogValue, ProductTemplate
from app.domain.products import (
    Product,
    ProductAttributeValue,
    ProductBarcode,
    ProductVariant,
    VariantAttributeValue,
)
from app.infrastructure.database import session_scope
from app.infrastructure.utils import normalize_text
from app.repositories import catalog_repository as catalog_repo
from app.repositories import product_repository as product_repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.search_query import parse_query
from app.services.sequence import next_number
from app.services.session import SessionContext
from app.services.validation import clean_name

BARCODE_RE = re.compile(r"^[A-Za-z0-9]{4,64}$")


@dataclass(frozen=True)
class VariantInfo:
    id: str
    sku: str
    price: int
    cost: int | None  # None si el usuario no puede ver costos
    is_active: bool
    attributes: tuple[tuple[str, str], ...]  # (propiedad, valor), por ejemplo ("Color", "Negro")


@dataclass(frozen=True)
class ProductSummary:
    id: str
    code: str
    name: str
    brand: str | None
    template_name: str
    price: int
    cost: int | None  # None si el usuario no puede ver costos
    is_active: bool
    variants_count: int


@dataclass(frozen=True)
class ProductDetail:
    id: str
    code: str  # también es el código de barras automático del producto
    name: str
    brand_value_id: str | None
    brand: str | None
    template_id: str
    template_name: str
    reference: str | None
    description: str | None
    price: int
    cost: int | None  # None si el usuario no puede ver costos
    is_active: bool
    attributes: tuple[tuple[str, str], ...]  # para mostrar: (propiedad, valor)
    raw_attribute_values: dict[str, str]  # para editar: id de propiedad -> id de valor o texto
    barcodes: tuple[str, ...]  # códigos adicionales (por ejemplo, del fabricante)
    variants: tuple[VariantInfo, ...]


@dataclass(frozen=True)
class SearchResult:
    variant_id: str
    sku: str
    product_id: str
    product_name: str
    brand: str | None
    template_name: str
    attributes: tuple[tuple[str, str], ...]
    price: int
    stock: int | None = None  # existencias; se llenan con el inventario (Entrega 4)

    @property
    def label(self) -> str:
        return " / ".join(value for _, value in self.attributes)


@dataclass(frozen=True)
class GenerationResult:
    created: int
    skipped: int


def _money(value: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValidationError(f"{field} debe ser un número entero en pesos, mayor o igual a 0.")
    return value


def _optional_text(value: str | None, max_length: int, field: str) -> str | None:
    text = (value or "").strip()
    if len(text) > max_length:
        raise ValidationError(f"{field} no puede superar {max_length} caracteres.")
    return text or None


def _abbreviation(text: str) -> str:
    cleaned = re.sub(r"[^A-Z0-9]", "", normalize_text(text).upper())
    return cleaned[:3] or "X"


def _unique_sku(session: Session, base: str) -> str:
    sku, counter = base, 2
    while product_repo.sku_exists(session, sku):
        sku = f"{base}-{counter}"
        counter += 1
    return sku


def _coerce_attribute_value(
    session: Session, attribute: Attribute, raw: str
) -> tuple[str | None, str | None]:
    """Valida un valor según el tipo de propiedad. Devuelve (texto, id de valor de catálogo)."""
    raw = (raw or "").strip()
    kind = attribute.data_type
    try:
        if kind == "catalog":
            value = catalog_repo.get_value(session, raw)
            if value is None or value.catalog_id != attribute.catalog_id or not value.is_active:
                raise ValueError
            return None, value.id
        if kind == "text":
            return raw[:200], None
        if kind == "int":
            return str(int(raw)), None
        if kind == "decimal":
            return str(Decimal(raw.replace(",", "."))), None
        if kind == "bool":
            answer = normalize_text(raw)
            if answer in {"true", "1", "si", "yes"}:
                return "true", None
            if answer in {"false", "0", "no"}:
                return "false", None
            raise ValueError
        if kind == "date":
            return date.fromisoformat(raw).isoformat(), None
    except (ValueError, InvalidOperation):
        raise ValidationError(f"El valor de '{attribute.name}' no es válido.") from None
    raise ValidationError(f"Tipo de propiedad desconocido: {kind}.")


def _apply_attribute_values(
    session: Session,
    product: Product,
    template: ProductTemplate,
    values: dict[str, str] | None,
) -> None:
    """Guarda las propiedades informativas del producto, comprobando las obligatorias."""
    informative = {ta.attribute_id: ta for ta in template.attributes if not ta.is_variant_axis}
    values = values or {}
    if set(values) - set(informative):
        raise ValidationError("Hay propiedades que no pertenecen a la plantilla del producto.")

    current = {row.attribute_id: row for row in product.attribute_values}
    kept: set[str] = set()
    for attribute_id, template_attribute in informative.items():
        raw = values.get(attribute_id)
        if raw is None or not str(raw).strip():
            if template_attribute.is_required:
                raise ValidationError(f"'{template_attribute.attribute.name}' es obligatorio.")
            continue
        value_text, catalog_value_id = _coerce_attribute_value(
            session, template_attribute.attribute, str(raw)
        )
        row = current.get(attribute_id)
        if row is None:
            row = ProductAttributeValue(attribute_id=attribute_id)
            product.attribute_values.append(row)
        row.value_text = value_text
        row.catalog_value_id = catalog_value_id
        kept.add(attribute_id)

    for attribute_id, row in current.items():
        if attribute_id not in kept:
            product.attribute_values.remove(row)


def _axis_pairs(variant: ProductVariant, template: ProductTemplate) -> tuple[tuple[str, str], ...]:
    order = {ta.attribute_id: ta.sort_order for ta in template.attributes}
    rows = sorted(variant.axis_values, key=lambda row: order.get(row.attribute_id, 0))
    return tuple((row.attribute.name, row.value.value) for row in rows)


class ProductService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    # ---------- consulta ----------

    def list_products(
        self, ctx: SessionContext, include_inactive: bool = False
    ) -> list[ProductSummary]:
        ctx.require("products.view")
        can_see_cost = ctx.has("reports.costs.view")
        with session_scope(self._factory) as session:
            return [
                ProductSummary(
                    id=p.id,
                    code=p.code,
                    name=p.name,
                    brand=p.brand.value if p.brand else None,
                    template_name=p.template.name,
                    price=p.price,
                    cost=p.cost if can_see_cost else None,
                    is_active=p.is_active,
                    variants_count=len(p.variants),
                )
                for p in product_repo.list_products(session, include_inactive)
            ]

    def get_product(self, ctx: SessionContext, product_id: str) -> ProductDetail:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return self._to_detail(self._get_product(session, product_id), ctx)

    def search(self, ctx: SessionContext, query: str, limit: int = 50) -> list[SearchResult]:
        """Ejemplos: 'negro 35', 'tenis beige <300k', '45k' o un código de barras escaneado."""
        ctx.require("products.view")
        parsed = parse_query(query)
        if not parsed.tokens and parsed.price_min is None and parsed.price_max is None:
            return []
        with session_scope(self._factory) as session:
            variants = product_repo.search_variants(
                session, parsed.tokens, limit, parsed.price_min, parsed.price_max
            )
            results = []
            for variant in variants:
                product = variant.product
                results.append(
                    SearchResult(
                        variant_id=variant.id,
                        sku=variant.sku,
                        product_id=product.id,
                        product_name=product.name,
                        brand=product.brand.value if product.brand else None,
                        template_name=product.template.name,
                        attributes=_axis_pairs(variant, product.template),
                        price=variant.price if variant.price is not None else product.price,
                    )
                )
            return results

    # ---------- productos ----------

    def create_product(
        self,
        ctx: SessionContext,
        *,
        name: str,
        template_id: str,
        brand_value_id: str | None = None,
        reference: str | None = None,
        description: str | None = None,
        price: int = 0,
        cost: int = 0,
        attribute_values: dict[str, str] | None = None,
    ) -> str:
        ctx.require("products.create")
        name = clean_name(name, "El nombre del producto", 150)
        price = _money(price, "El precio")
        cost = _money(cost, "El costo")
        if cost:
            ctx.require("reports.costs.view")
        reference = _optional_text(reference, 60, "La referencia")
        description = _optional_text(description, 2000, "La descripción")

        with session_scope(self._factory) as session:
            template = catalog_repo.get_template(session, template_id)
            if template is None or not template.is_active:
                raise NotFoundError("La plantilla no existe o está archivada.")
            self._check_brand(session, brand_value_id)

            product = Product(
                code=f"P{next_number(session, 'product'):05d}",
                name=name,
                name_normalized=normalize_text(name),
                template_id=template.id,
                brand_value_id=brand_value_id,
                reference=reference,
                description=description,
                price=price,
                cost=cost,
                created_by=ctx.user_id,
            )
            session.add(product)
            session.flush()
            _apply_attribute_values(session, product, template, attribute_values)

            axes = [ta for ta in template.attributes if ta.is_variant_axis]
            if not axes:  # sin ejes: el producto tiene una única variante
                self._create_variant(session, ctx, product, axes, ())

            record_event(
                session,
                "products.created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product.id,
                details={"code": product.code, "name": name},
            )
            return product.id

    def update_product(
        self,
        ctx: SessionContext,
        product_id: str,
        *,
        name: str,
        price: int,
        brand_value_id: str | None = None,
        reference: str | None = None,
        description: str | None = None,
        cost: int | None = None,
        attribute_values: dict[str, str] | None = None,
    ) -> None:
        """Edita un producto. La plantilla no cambia.

        cost=None deja el costo como está (cambiarlo exige poder ver costos).
        attribute_values=None deja las propiedades informativas como están.
        """
        ctx.require("products.edit")
        name = clean_name(name, "El nombre del producto", 150)
        price = _money(price, "El precio")
        if cost is not None:
            ctx.require("reports.costs.view")
            cost = _money(cost, "El costo")
        reference = _optional_text(reference, 60, "La referencia")
        description = _optional_text(description, 2000, "La descripción")

        with session_scope(self._factory) as session:
            product = self._get_product(session, product_id)
            self._check_brand(session, brand_value_id)
            product.name = name
            product.name_normalized = normalize_text(name)
            product.brand_value_id = brand_value_id
            product.reference = reference
            product.description = description
            product.price = price
            if cost is not None:
                product.cost = cost
            if attribute_values is not None:
                _apply_attribute_values(session, product, product.template, attribute_values)
            record_event(
                session,
                "products.updated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product.id,
            )

    def set_active(self, ctx: SessionContext, product_id: str, active: bool) -> None:
        ctx.require("products.archive")
        with session_scope(self._factory) as session:
            product = self._get_product(session, product_id)
            product.is_active = active
            record_event(
                session,
                "products.activated" if active else "products.archived",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product.id,
            )

    # ---------- códigos de barras (por producto) ----------

    def add_barcode(self, ctx: SessionContext, product_id: str, barcode: str) -> None:
        """Agrega un código adicional (por ejemplo, el del fabricante) al producto.
        El código automático del producto es su propio código (P00012)."""
        ctx.require("products.edit")
        code = (barcode or "").strip()
        if not BARCODE_RE.match(code):
            raise ValidationError(
                "El código debe tener de 4 a 64 caracteres, solo letras y números."
            )
        with session_scope(self._factory) as session:
            product = self._get_product(session, product_id)
            if (
                product_repo.get_barcode(session, code) is not None
                or product_repo.get_product_by_code(session, code.upper()) is not None
            ):
                raise ValidationError("Ese código ya está asignado a un producto.")
            session.add(ProductBarcode(product_id=product.id, barcode=code))
            record_event(
                session,
                "products.barcode_added",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product.id,
                details={"barcode": code},
            )

    def remove_barcode(self, ctx: SessionContext, barcode: str) -> None:
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            row = product_repo.get_barcode(session, (barcode or "").strip())
            if row is None:
                raise NotFoundError("Ese código no existe.")
            product_id, code = row.product_id, row.barcode
            session.delete(row)
            record_event(
                session,
                "products.barcode_removed",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product_id,
                details={"barcode": code},
            )

    # ---------- variantes ----------

    def generate_variants(
        self, ctx: SessionContext, product_id: str, axis_values: dict[str, list[str]]
    ) -> GenerationResult:
        """Crea todas las combinaciones de los ejes (por ejemplo colores x tallas).
        Las que ya existen se omiten, así se puede repetir sin duplicar."""
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            product = self._get_product(session, product_id)
            axes = [ta for ta in product.template.attributes if ta.is_variant_axis]
            if set(axis_values) != {ta.attribute_id for ta in axes}:
                names = ", ".join(ta.attribute.name for ta in axes) or "ninguno"
                raise ValidationError(f"Debes elegir valores para todos los ejes: {names}.")

            value_lists: list[list[CatalogValue]] = []
            for axis in axes:
                ids = list(dict.fromkeys(axis_values[axis.attribute_id]))
                if not ids:
                    raise ValidationError(f"Elige al menos un valor para {axis.attribute.name}.")
                values = []
                for value_id in ids:
                    value = catalog_repo.get_value(session, value_id)
                    if (
                        value is None
                        or value.catalog_id != axis.attribute.catalog_id
                        or not value.is_active
                    ):
                        raise ValidationError(f"Valor no válido para {axis.attribute.name}.")
                    values.append(value)
                value_lists.append(values)

            created = skipped = 0
            for combination in itertools.product(*value_lists):
                if self._create_variant(session, ctx, product, axes, combination) is None:
                    skipped += 1
                else:
                    created += 1

            record_event(
                session,
                "variants.generated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product.id,
                details={"created": created, "skipped": skipped},
            )
            return GenerationResult(created, skipped)

    def set_variant_price(self, ctx: SessionContext, variant_id: str, price: int | None) -> None:
        """price=None significa usar el precio del producto."""
        ctx.require("products.edit")
        if price is not None:
            price = _money(price, "El precio")
        with session_scope(self._factory) as session:
            variant = self._get_variant(session, variant_id)
            variant.price = price
            record_event(
                session,
                "variants.price_changed",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product_variant",
                entity_id=variant.id,
                details={"price": price},
            )

    def set_variant_cost(self, ctx: SessionContext, variant_id: str, cost: int | None) -> None:
        """cost=None significa usar el costo del producto. Exige poder ver costos."""
        ctx.require("products.edit")
        ctx.require("reports.costs.view")
        if cost is not None:
            cost = _money(cost, "El costo")
        with session_scope(self._factory) as session:
            variant = self._get_variant(session, variant_id)
            variant.cost = cost
            record_event(
                session,
                "variants.cost_changed",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product_variant",
                entity_id=variant.id,
            )

    def set_variant_active(self, ctx: SessionContext, variant_id: str, active: bool) -> None:
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            variant = self._get_variant(session, variant_id)
            variant.is_active = active
            record_event(
                session,
                "variants.activated" if active else "variants.deactivated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product_variant",
                entity_id=variant.id,
            )

    def delete_variant(self, ctx: SessionContext, variant_id: str) -> None:
        """Elimina una variante creada por error. Solo si nunca tuvo existencias registradas
        (ni positivas ni negativas); si las tuvo, solo se puede desactivar."""
        ctx.require("products.archive")
        with session_scope(self._factory) as session:
            variant = self._get_variant(session, variant_id)
            if product_repo.variant_has_stock_records(session, variant.id):
                raise ValidationError(
                    "Esta variante tiene o tuvo existencias registradas y no se puede "
                    "eliminar. Puedes desactivarla."
                )
            sku, product_id = variant.sku, variant.product_id
            session.delete(variant)
            record_event(
                session,
                "variants.deleted",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product_id,
                details={"sku": sku},
            )

    # ---------- internos ----------

    @staticmethod
    def _create_variant(
        session: Session,
        ctx: SessionContext,
        product: Product,
        axes: list,
        combination: tuple[CatalogValue, ...],
    ) -> ProductVariant | None:
        key = ";".join(sorted(value.id for value in combination))
        if product_repo.get_variant_by_key(session, product.id, key) is not None:
            return None
        base = "-".join([product.code, *(_abbreviation(value.value) for value in combination)])
        variant = ProductVariant(
            product_id=product.id,
            sku=_unique_sku(session, base),
            combination_key=key,
            created_by=ctx.user_id,
        )
        variant.axis_values = [
            VariantAttributeValue(attribute_id=axis.attribute_id, catalog_value_id=value.id)
            for axis, value in zip(axes, combination, strict=True)
        ]
        session.add(variant)
        session.flush()
        return variant

    @staticmethod
    def _check_brand(session: Session, brand_value_id: str | None) -> None:
        if brand_value_id is None:
            return
        value = catalog_repo.get_value(session, brand_value_id)
        catalog = catalog_repo.get_catalog(session, value.catalog_id) if value else None
        if value is None or catalog is None or catalog.code != "marca" or not value.is_active:
            raise ValidationError("La marca no es válida.")

    @staticmethod
    def _get_product(session: Session, product_id: str) -> Product:
        product = product_repo.get_product(session, product_id)
        if product is None:
            raise NotFoundError("El producto no existe.")
        return product

    @staticmethod
    def _get_variant(session: Session, variant_id: str) -> ProductVariant:
        variant = product_repo.get_variant(session, variant_id)
        if variant is None:
            raise NotFoundError("La variante no existe.")
        return variant

    @staticmethod
    def _to_detail(product: Product, ctx: SessionContext) -> ProductDetail:
        can_see_cost = ctx.has("reports.costs.view")
        template = product.template
        variants = tuple(
            VariantInfo(
                id=v.id,
                sku=v.sku,
                price=v.price if v.price is not None else product.price,
                cost=(v.cost if v.cost is not None else product.cost) if can_see_cost else None,
                is_active=v.is_active,
                attributes=_axis_pairs(v, template),
            )
            for v in product.variants
        )
        attributes = tuple(
            (
                row.attribute.name,
                row.catalog_value.value if row.catalog_value else (row.value_text or ""),
            )
            for row in product.attribute_values
        )
        raw_values = {
            row.attribute_id: row.catalog_value_id or row.value_text or ""
            for row in product.attribute_values
        }
        return ProductDetail(
            id=product.id,
            code=product.code,
            name=product.name,
            brand_value_id=product.brand_value_id,
            brand=product.brand.value if product.brand else None,
            template_id=template.id,
            template_name=template.name,
            reference=product.reference,
            description=product.description,
            price=product.price,
            cost=product.cost if can_see_cost else None,
            is_active=product.is_active,
            attributes=attributes,
            raw_attribute_values=raw_values,
            barcodes=tuple(sorted(b.barcode for b in product.barcodes)),
            variants=variants,
        )
