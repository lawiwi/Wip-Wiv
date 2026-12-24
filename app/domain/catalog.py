"""Catálogos, propiedades reutilizables y plantillas de producto."""

from sqlalchemy import Boolean, ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import AuditMixin, Base, UUIDPrimaryKeyMixin


class Catalog(UUIDPrimaryKeyMixin, AuditMixin, Base):
    """Lista reutilizable de valores: colores, tallas, marcas, materiales..."""

    __tablename__ = "catalogs"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class CatalogValue(UUIDPrimaryKeyMixin, AuditMixin, Base):
    __tablename__ = "catalog_values"
    __table_args__ = (
        UniqueConstraint(
            "catalog_id",
            "value_normalized",
            name="uq_catalog_values_catalog_id_value_normalized",
        ),
    )

    catalog_id: Mapped[str] = mapped_column(String(36), ForeignKey("catalogs.id"), index=True)
    value: Mapped[str] = mapped_column(String(80))
    value_normalized: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class Attribute(UUIDPrimaryKeyMixin, AuditMixin, Base):
    """Propiedad reutilizable (Color, Talla, Material...). Tipos: text, int, decimal, bool,
    date o catalog (valor tomado de un catálogo)."""

    __tablename__ = "attributes"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    data_type: Mapped[str] = mapped_column(String(10))
    catalog_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("catalogs.id"), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class ProductTemplate(UUIDPrimaryKeyMixin, AuditMixin, Base):
    __tablename__ = "product_templates"

    name: Mapped[str] = mapped_column(String(100))
    name_normalized: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    attributes: Mapped[list["TemplateAttribute"]] = relationship(
        back_populates="template",
        order_by="TemplateAttribute.sort_order",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class TemplateAttribute(UUIDPrimaryKeyMixin, Base):
    """Propiedad dentro de una plantilla: eje de variante (talla, color) o informativa."""

    __tablename__ = "template_attributes"
    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "attribute_id",
            name="uq_template_attributes_template_id_attribute_id",
        ),
    )

    template_id: Mapped[str] = mapped_column(String(36), ForeignKey("product_templates.id"))
    attribute_id: Mapped[str] = mapped_column(String(36), ForeignKey("attributes.id"))
    is_variant_axis: Mapped[bool] = mapped_column(Boolean, default=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    template: Mapped[ProductTemplate] = relationship(back_populates="attributes")
    attribute: Mapped[Attribute] = relationship(lazy="selectin")
