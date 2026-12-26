"""Entrada rápida de variantes escritas como texto («3 negros L»)."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.catalog import CatalogValue
from app.domain.products import Product
from app.infrastructure.database import session_scope
from app.infrastructure.utils import normalize_text
from app.repositories import catalog_admin_repository as admin_repo
from app.repositories import catalog_repository as catalog_repo
from app.repositories import product_repository as product_repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.product_service import ProductService
from app.services.quick_entry_parser import AxisSpec, ParsedLine, ValueSpec, parse_text
from app.services.session import SessionContext


@dataclass(frozen=True)
class QuickEntryPreview:
    axes: tuple[tuple[str, str], ...]  # (id de la propiedad, nombre), en el orden de la plantilla
    lines: tuple[ParsedLine, ...]
    total_quantity: int  # suma de las cantidades de las líneas válidas
    new_values: tuple[tuple[str, str], ...]  # (tipo de variante, valor) que se crearán

    @property
    def valid(self) -> bool:
        return bool(self.lines) and all(line.ok for line in self.lines)


@dataclass(frozen=True)
class QuickEntryResult:
    created: int
    existing: int
    new_values: int
    total_quantity: int


class QuickEntryService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def preview(self, ctx: SessionContext, product_id: str, text: str) -> QuickEntryPreview:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            product = self._get_product(session, product_id)
            return self._build_preview(self._specs(session, product), text)

    def apply(self, ctx: SessionContext, product_id: str, text: str) -> QuickEntryResult:
        """Crea las variantes que falten (y los valores nuevos de catálogo). Si alguna línea
        tiene problemas no se crea nada."""
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            product = self._get_product(session, product_id)
            axes = [ta for ta in product.template.attributes if ta.is_variant_axis]
            if not axes:
                raise ValidationError(
                    "Este producto no tiene variantes por color o talla: tiene una única variante."
                )
            preview = self._build_preview(self._specs(session, product), text)
            if not preview.lines:
                raise ValidationError("Escribe al menos una línea.")
            problems = [line for line in preview.lines if not line.ok]
            if problems:
                raise ValidationError(
                    f"Hay {len(problems)} línea(s) con problemas. "
                    "Corrígelas antes de crear las variantes."
                )

            resolved: dict[tuple[str, str], CatalogValue] = {}
            new_count = 0
            combinations: dict[tuple[str, ...], tuple[CatalogValue, ...]] = {}
            for line in preview.lines:
                by_axis = {a.attribute_id: a for a in line.assignments}
                values = []
                for axis in axes:
                    assignment = by_axis[axis.attribute_id]
                    if assignment.value_id is not None:
                        value = catalog_repo.get_value(session, assignment.value_id)
                    else:
                        key = (axis.attribute_id, normalize_text(assignment.text))
                        value = resolved.get(key)
                        if value is None:
                            value, was_new = self._get_or_create_value(
                                session, ctx, axis.attribute.catalog_id, assignment.text
                            )
                            resolved[key] = value
                            new_count += int(was_new)
                    values.append(value)
                combinations.setdefault(tuple(v.id for v in values), tuple(values))

            created = existing = 0
            for combination in combinations.values():
                variant = ProductService._create_variant(session, ctx, product, axes, combination)
                if variant is None:
                    existing += 1
                else:
                    created += 1

            record_event(
                session,
                "variants.quick_entry",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product",
                entity_id=product.id,
                details={
                    "lines": len(preview.lines),
                    "created": created,
                    "existing": existing,
                    "new_values": new_count,
                    "units": preview.total_quantity,
                },
            )
            return QuickEntryResult(created, existing, new_count, preview.total_quantity)

    # ---------- internos ----------

    @staticmethod
    def _get_product(session: Session, product_id: str) -> Product:
        product = product_repo.get_product(session, product_id)
        if product is None:
            raise NotFoundError("El producto no existe.")
        return product

    @staticmethod
    def _specs(session: Session, product: Product) -> list[AxisSpec]:
        specs = []
        for ta in product.template.attributes:
            if not ta.is_variant_axis:
                continue
            catalog_id = ta.attribute.catalog_id
            values = admin_repo.list_values_ordered(session, catalog_id) if catalog_id else []
            specs.append(
                AxisSpec(
                    ta.attribute_id,
                    ta.attribute.name,
                    tuple(ValueSpec(v.id, v.value) for v in values),
                )
            )
        return specs

    @staticmethod
    def _build_preview(specs: list[AxisSpec], text: str) -> QuickEntryPreview:
        lines = parse_text(text, specs)
        names = {spec.attribute_id: spec.name for spec in specs}
        seen: set[tuple[str, str]] = set()
        new_values: list[tuple[str, str]] = []
        for line in lines:
            if not line.ok:
                continue
            for assignment in line.assignments:
                if assignment.value_id is None:
                    key = (assignment.attribute_id, normalize_text(assignment.text))
                    if key not in seen:
                        seen.add(key)
                        new_values.append((names[assignment.attribute_id], assignment.text))
        total = sum(line.quantity or 0 for line in lines if line.ok)
        return QuickEntryPreview(
            axes=tuple((spec.attribute_id, spec.name) for spec in specs),
            lines=tuple(lines),
            total_quantity=total,
            new_values=tuple(new_values),
        )

    @staticmethod
    def _get_or_create_value(
        session: Session, ctx: SessionContext, catalog_id: str, text: str
    ) -> tuple[CatalogValue, bool]:
        normalized = normalize_text(text)
        existing = catalog_repo.get_value_by_normalized(session, catalog_id, normalized)
        if existing is not None:
            existing.is_active = True
            return existing, False
        value = CatalogValue(
            catalog_id=catalog_id,
            value=text,
            value_normalized=normalized,
            sort_order=catalog_repo.next_sort_order(session, catalog_id),
            created_by=ctx.user_id,
        )
        session.add(value)
        session.flush()
        return value, True
