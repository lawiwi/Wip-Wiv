"""Plantillas de producto: qué propiedades tiene cada tipo de producto."""

from dataclasses import dataclass

from sqlalchemy.orm import Session, sessionmaker

from app.domain.catalog import ProductTemplate, TemplateAttribute
from app.infrastructure.database import session_scope
from app.infrastructure.utils import normalize_text
from app.repositories import catalog_repository as repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.session import SessionContext
from app.services.validation import clean_name


@dataclass(frozen=True)
class TemplateAttributeSpec:
    """Propiedad que se quiere incluir al crear una plantilla."""

    attribute_id: str
    is_variant_axis: bool = False
    is_required: bool = False


@dataclass(frozen=True)
class TemplateAttributeInfo:
    attribute_id: str
    name: str
    data_type: str
    catalog_id: str | None
    is_variant_axis: bool
    is_required: bool


@dataclass(frozen=True)
class TemplateInfo:
    id: str
    name: str
    description: str | None
    is_active: bool
    attributes: tuple[TemplateAttributeInfo, ...]


class TemplateService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def list_templates(
        self, ctx: SessionContext, include_inactive: bool = False
    ) -> list[TemplateInfo]:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return [
                TemplateInfo(
                    id=t.id,
                    name=t.name,
                    description=t.description,
                    is_active=t.is_active,
                    attributes=tuple(
                        TemplateAttributeInfo(
                            attribute_id=ta.attribute_id,
                            name=ta.attribute.name,
                            data_type=ta.attribute.data_type,
                            catalog_id=ta.attribute.catalog_id,
                            is_variant_axis=ta.is_variant_axis,
                            is_required=ta.is_required,
                        )
                        for ta in t.attributes
                    ),
                )
                for t in repo.list_templates(session, include_inactive)
            ]

    def create_template(
        self,
        ctx: SessionContext,
        name: str,
        description: str | None,
        attributes: list[TemplateAttributeSpec],
    ) -> str:
        ctx.require("products.create")
        name = clean_name(name, "El nombre de la plantilla", 100)
        normalized = normalize_text(name)
        description = (description or "").strip() or None
        if description and len(description) > 200:
            raise ValidationError("La descripción no puede superar 200 caracteres.")
        ids = [spec.attribute_id for spec in attributes]
        if len(set(ids)) != len(ids):
            raise ValidationError("Una propiedad no puede repetirse en la plantilla.")

        with session_scope(self._factory) as session:
            if repo.get_template_by_normalized_name(session, normalized) is not None:
                raise ValidationError("Ya existe una plantilla con ese nombre.")

            rows = []
            for order, spec in enumerate(attributes):
                attribute = repo.get_attribute(session, spec.attribute_id)
                if attribute is None or not attribute.is_active:
                    raise NotFoundError("Una de las propiedades no existe.")
                if spec.is_variant_axis and attribute.data_type != "catalog":
                    raise ValidationError(
                        f"'{attribute.name}' no puede ser un eje de variante: "
                        "debe ser una propiedad de tipo catálogo."
                    )
                rows.append(
                    TemplateAttribute(
                        attribute_id=attribute.id,
                        is_variant_axis=spec.is_variant_axis,
                        is_required=spec.is_required or spec.is_variant_axis,
                        sort_order=order,
                    )
                )

            template = ProductTemplate(
                name=name,
                name_normalized=normalized,
                description=description,
                created_by=ctx.user_id,
            )
            template.attributes = rows
            session.add(template)
            session.flush()
            record_event(
                session,
                "templates.created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product_template",
                entity_id=template.id,
                details={"name": name, "attributes": len(rows)},
            )
            return template.id

    def set_active(self, ctx: SessionContext, template_id: str, active: bool) -> None:
        ctx.require("products.archive")
        with session_scope(self._factory) as session:
            template = repo.get_template(session, template_id)
            if template is None:
                raise NotFoundError("La plantilla no existe.")
            template.is_active = active
            record_event(
                session,
                "templates.activated" if active else "templates.deactivated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="product_template",
                entity_id=template.id,
            )
