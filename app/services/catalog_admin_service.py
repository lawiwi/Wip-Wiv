"""Mantenimiento de catálogos (orden, fijados, renombrar, eliminar y reemplazar valores)
y tipos de variante adicionales para los productos."""

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.catalog import (
    Attribute,
    Catalog,
    CatalogValue,
    ProductTemplate,
    TemplateAttribute,
)
from app.domain.products import ProductVariant
from app.infrastructure.database import session_scope
from app.infrastructure.utils import normalize_text
from app.repositories import catalog_admin_repository as admin_repo
from app.repositories import catalog_repository as repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.session import SessionContext
from app.services.validation import clean_name


@dataclass(frozen=True)
class CatalogValueInfo:
    id: str
    value: str
    is_active: bool
    is_pinned: bool


@dataclass(frozen=True)
class UsageLine:
    code: str
    name: str
    detail: str


@dataclass(frozen=True)
class ValueUsage:
    lines: tuple[UsageLine, ...]

    @property
    def in_use(self) -> bool:
        return bool(self.lines)


@dataclass(frozen=True)
class ReplaceResult:
    variants: int
    properties: int
    brands: int


@dataclass(frozen=True)
class VariantTypeInfo:
    attribute_id: str
    name: str
    catalog_id: str


def _usage(session: Session, value_id: str) -> ValueUsage:
    lines: list[UsageLine] = []
    for product, count in admin_repo.variant_usage(session, value_id):
        lines.append(UsageLine(product.code, product.name, f"{count} variante(s)"))
    for product in admin_repo.info_usage(session, value_id):
        lines.append(UsageLine(product.code, product.name, "propiedad del producto"))
    for product in admin_repo.brand_usage(session, value_id):
        lines.append(UsageLine(product.code, product.name, "marca"))
    return ValueUsage(tuple(lines))


def usage_message(usage: ValueUsage, limit: int = 5) -> str:
    shown = [f"• {line.code} {line.name}: {line.detail}" for line in usage.lines[:limit]]
    extra = len(usage.lines) - limit
    if extra > 0:
        shown.append(f"… y {extra} más")
    return "\n".join(shown)


def _natural_key(value: CatalogValue) -> tuple[int, int, str]:
    """Números primero (34, 35, 40), luego texto en orden alfabético."""
    text = value.value_normalized
    return (0, int(text), "") if text.isdigit() else (1, 0, text)


def _unique_code(base: str, exists) -> str:
    code, counter = base, 2
    while exists(code):
        code = f"{base}_{counter}"
        counter += 1
    return code


class CatalogAdminService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    # ---------- consulta ----------

    def list_values(
        self, ctx: SessionContext, catalog_id: str, include_inactive: bool = False
    ) -> list[CatalogValueInfo]:
        """Valores del catálogo: primero los fijados, luego según el orden definido."""
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return [
                CatalogValueInfo(v.id, v.value, v.is_active, v.is_pinned)
                for v in admin_repo.list_values_ordered(session, catalog_id, include_inactive)
            ]

    def value_usage(self, ctx: SessionContext, value_id: str) -> ValueUsage:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            if repo.get_value(session, value_id) is None:
                raise NotFoundError("El valor no existe.")
            return _usage(session, value_id)

    # ---------- orden ----------

    def set_pinned(self, ctx: SessionContext, value_id: str, pinned: bool) -> None:
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            value = self._get_value(session, value_id)
            value.is_pinned = pinned
            record_event(
                session,
                "catalogs.value_pinned" if pinned else "catalogs.value_unpinned",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog_value",
                entity_id=value.id,
            )

    def reorder(self, ctx: SessionContext, catalog_id: str, ordered_ids: list[str]) -> None:
        """Define el orden manual. Debe incluir todos los valores del catálogo (también los
        desactivados). Los fijados siguen mostrándose primero."""
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            if repo.get_catalog(session, catalog_id) is None:
                raise NotFoundError("El catálogo no existe.")
            values = {v.id: v for v in admin_repo.list_values_ordered(session, catalog_id, True)}
            if len(ordered_ids) != len(values) or set(ordered_ids) != set(values):
                raise ValidationError("La lista de valores a ordenar no coincide con el catálogo.")
            for position, value_id in enumerate(ordered_ids):
                values[value_id].sort_order = position
            record_event(
                session,
                "catalogs.reordered",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog",
                entity_id=catalog_id,
            )

    def sort_alphabetically(self, ctx: SessionContext, catalog_id: str) -> None:
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            if repo.get_catalog(session, catalog_id) is None:
                raise NotFoundError("El catálogo no existe.")
            values = admin_repo.list_values_ordered(session, catalog_id, True)
            for position, value in enumerate(sorted(values, key=_natural_key)):
                value.sort_order = position
            record_event(
                session,
                "catalogs.sorted",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog",
                entity_id=catalog_id,
            )

    # ---------- renombrar, eliminar y reemplazar ----------

    def rename_value(self, ctx: SessionContext, value_id: str, new_text: str) -> None:
        ctx.require("products.edit")
        text = clean_name(new_text, "El valor", 80)
        normalized = normalize_text(text)
        with session_scope(self._factory) as session:
            value = self._get_value(session, value_id)
            clash = repo.get_value_by_normalized(session, value.catalog_id, normalized)
            if clash is not None and clash.id != value.id:
                raise ValidationError(
                    f"Ya existe «{clash.value}» en este catálogo. "
                    "Si es el mismo valor, usa «Reemplazar por…»."
                )
            previous = value.value
            value.value = text
            value.value_normalized = normalized
            record_event(
                session,
                "catalogs.value_renamed",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog_value",
                entity_id=value.id,
                details={"from": previous, "to": text},
            )

    def delete_value(self, ctx: SessionContext, value_id: str) -> None:
        """Elimina un valor solo si ningún producto lo usa."""
        ctx.require("products.archive")
        with session_scope(self._factory) as session:
            value = self._get_value(session, value_id)
            usage = _usage(session, value.id)
            if usage.in_use:
                raise ValidationError(
                    f"«{value.value}» está en uso y no se puede eliminar:\n"
                    f"{usage_message(usage)}\n\n"
                    "Puedes reemplazarlo por otro valor o desactivarlo."
                )
            text = value.value
            session.delete(value)
            record_event(
                session,
                "catalogs.value_deleted",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog_value",
                entity_id=value_id,
                details={"value": text},
            )

    def replace_value(self, ctx: SessionContext, old_id: str, new_id: str) -> ReplaceResult:
        """Cambia, en todos los productos, un valor por otro del mismo catálogo
        (por ejemplo «Negroo» por «Negro»). El valor anterior queda sin uso."""
        ctx.require("products.archive")
        if old_id == new_id:
            raise ValidationError("Elige un valor distinto.")
        with session_scope(self._factory) as session:
            old = self._get_value(session, old_id)
            new = self._get_value(session, new_id)
            if old.catalog_id != new.catalog_id:
                raise ValidationError("Los dos valores deben ser del mismo catálogo.")
            if not new.is_active:
                raise ValidationError("El valor de destino está desactivado.")

            changes = []
            conflicts = []
            for row in admin_repo.variant_rows_with_value(session, old_id):
                variant = session.get(ProductVariant, row.variant_id)
                parts = [
                    new_id if part == old_id else part
                    for part in variant.combination_key.split(";")
                ]
                new_key = ";".join(sorted(parts))
                clash = next(
                    (
                        other
                        for other in variant.product.variants
                        if other.id != variant.id and other.combination_key == new_key
                    ),
                    None,
                )
                if clash is not None:
                    conflicts.append(
                        f"• {variant.product.code} {variant.product.name}: "
                        f"{variant.sku} y {clash.sku}"
                    )
                changes.append((row, variant, new_key))

            if conflicts:
                raise ValidationError(
                    f"No se puede reemplazar: en estos productos ya existe la misma "
                    f"combinación con «{new.value}». Elimina o desactiva una de las dos "
                    "variantes primero:\n" + "\n".join(conflicts[:5])
                )

            for row, variant, new_key in changes:
                row.catalog_value_id = new_id
                variant.combination_key = new_key
            info_rows = admin_repo.info_rows_with_value(session, old_id)
            for info_row in info_rows:
                info_row.catalog_value_id = new_id
            brand_products = admin_repo.brand_usage(session, old_id)
            for product in brand_products:
                product.brand_value_id = new_id

            record_event(
                session,
                "catalogs.value_replaced",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog_value",
                entity_id=old_id,
                details={
                    "from": old.value,
                    "to": new.value,
                    "variants": len(changes),
                    "properties": len(info_rows),
                    "brands": len(brand_products),
                },
            )
            return ReplaceResult(len(changes), len(info_rows), len(brand_products))

    # ---------- otros tipos de variante ----------

    def list_variant_types(self, ctx: SessionContext) -> list[VariantTypeInfo]:
        """Propiedades de tipo catálogo que se pueden usar como variante (Diseño, Material...)."""
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return [
                VariantTypeInfo(a.id, a.name, a.catalog_id)
                for a in admin_repo.list_catalog_attributes(session)
                if a.catalog_id
            ]

    def create_variant_type(self, ctx: SessionContext, name: str) -> str:
        """Crea un tipo de variante nuevo (por ejemplo «Diseño») con su propio catálogo.
        Devuelve el id de la propiedad."""
        ctx.require("products.edit")
        name = clean_name(name, "El nombre del tipo de variante", 80)
        normalized = normalize_text(name)
        with session_scope(self._factory) as session:
            if any(normalize_text(a.name) == normalized for a in repo.list_attributes(session)):
                raise ValidationError("Ya existe un tipo de variante con ese nombre.")

            base = re.sub(r"[^a-z0-9]+", "_", normalized).strip("_") or "tipo"
            catalog = Catalog(
                code=_unique_code(base, lambda c: repo.get_catalog_by_code(session, c) is not None),
                name=name,
                created_by=ctx.user_id,
            )
            session.add(catalog)
            session.flush()
            attribute = Attribute(
                code=_unique_code(
                    base, lambda c: repo.get_attribute_by_code(session, c) is not None
                ),
                name=name,
                data_type="catalog",
                catalog_id=catalog.id,
                created_by=ctx.user_id,
            )
            session.add(attribute)
            session.flush()
            record_event(
                session,
                "attributes.variant_type_created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="attribute",
                entity_id=attribute.id,
                details={"name": name},
            )
            return attribute.id

    def template_with_extras(
        self, ctx: SessionContext, base_template_id: str, extra_attribute_ids: list[str]
    ) -> str:
        """Plantilla para un producto con tipos de variante adicionales."""
        ctx.require("products.create")
        extras = list(dict.fromkeys(extra_attribute_ids))
        if not extras:
            return base_template_id

        with session_scope(self._factory) as session:
            base = repo.get_template(session, base_template_id)
            if base is None or not base.is_active:
                raise NotFoundError("La plantilla no existe o está archivada.")
            base_rows = {ta.attribute_id: ta for ta in base.attributes}

            attributes = []
            for attribute_id in extras:
                attribute = repo.get_attribute(session, attribute_id)
                if attribute is None or not attribute.is_active:
                    raise NotFoundError("Uno de los tipos de variante no existe.")
                if attribute.data_type != "catalog":
                    raise ValidationError(f"'{attribute.name}' no puede ser un tipo de variante.")
                row = base_rows.get(attribute.id)
                if row is not None and row.is_variant_axis:
                    raise ValidationError(f"'{attribute.name}' ya es una variante de la plantilla.")
                attributes.append(attribute)

            name = f"{base.name} + {', '.join(a.name for a in attributes)}"
            if len(name) > 100:
                raise ValidationError("El nombre de la plantilla resultante es demasiado largo.")
            normalized = normalize_text(name)
            existing = repo.get_template_by_normalized_name(session, normalized)
            if existing is not None:
                existing.is_active = True
                return existing.id

            promoted = {attribute.id for attribute in attributes}
            rows = []
            order = 0
            for ta in base.attributes:
                if ta.attribute_id in promoted:
                    continue
                rows.append(
                    TemplateAttribute(
                        attribute_id=ta.attribute_id,
                        is_variant_axis=ta.is_variant_axis,
                        is_required=ta.is_required,
                        sort_order=order,
                    )
                )
                order += 1

            for attribute in attributes:
                rows.append(
                    TemplateAttribute(
                        attribute_id=attribute.id,
                        is_variant_axis=True,
                        is_required=True,
                        sort_order=order,
                    )
                )
                order += 1

            template = ProductTemplate(
                name=name,
                name_normalized=normalized,
                description="Creada automáticamente al agregar otro tipo de variante",
                created_by=ctx.user_id,
            )
            template.attributes = rows
            session.add(template)
            session.flush()
            record_event(
                session,
                "templates.created_with_extras",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product_template",
                entity_id=template.id,
                details={"name": name},
            )
            return template.id

    # ---------- internos ----------

    @staticmethod
    def _get_value(session: Session, value_id: str) -> CatalogValue:
        value = repo.get_value(session, value_id)
        if value is None:
            raise NotFoundError("El valor no existe.")
        return value
