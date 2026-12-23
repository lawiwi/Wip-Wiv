"""Productos, variantes, códigos de barras y secuencias de numeración."""

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.catalog import Attribute, CatalogValue, ProductTemplate
from app.infrastructure.database import AuditMixin, Base, UUIDPrimaryKeyMixin


class NumberSequence(Base):
    """Contador por nombre (por ejemplo 'product'). Usa el nombre como clave: es la
    única tabla que no lleva UUID."""

    __tablename__ = "number_sequences"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, default=0)


class Product(UUIDPrimaryKeyMixin, AuditMixin, Base):
    __tablename__ = "products"

    code: Mapped[str] = mapped_column(String(12), unique=True)
    name: Mapped[str] = mapped_column(String(150))
    name_normalized: Mapped[str] = mapped_column(String(150), index=True)
    template_id: Mapped[str] = mapped_column(String(36), ForeignKey("product_templates.id"))
    brand_value_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("catalog_values.id"), nullable=True
    )
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost: Mapped[int] = mapped_column(Integer, default=0)
    price: Mapped[int] = mapped_column(Integer, default=0)
    image_path: Mapped[str | None] = mapped_column(String(260), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    template: Mapped[ProductTemplate] = relationship(lazy="selectin")
    brand: Mapped[CatalogValue | None] = relationship(lazy="selectin")
    attribute_values: Mapped[list["ProductAttributeValue"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", lazy="selectin"
    )
    variants: Mapped[list["ProductVariant"]] = relationship(
        back_populates="product", order_by="ProductVariant.sku", lazy="selectin"
    )
    barcodes: Mapped[list["ProductBarcode"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class ProductBarcode(UUIDPrimaryKeyMixin, Base):
    """Código de barras adicional del producto (por ejemplo, el del fabricante).

    El código automático del producto es su propio código (P00012) y no se guarda aquí.
    Un código identifica al producto completo; la variante se elige al vender.
    """

    __tablename__ = "product_barcodes"

    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), index=True)
    barcode: Mapped[str] = mapped_column(String(64), unique=True)


class ProductAttributeValue(UUIDPrimaryKeyMixin, Base):
    """Valor de una propiedad informativa del producto (material, origen...)."""

    __tablename__ = "product_attribute_values"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "attribute_id",
            name="uq_product_attribute_values_product_id_attribute_id",
        ),
    )

    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"))
    attribute_id: Mapped[str] = mapped_column(String(36), ForeignKey("attributes.id"))
    value_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    catalog_value_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("catalog_values.id"), nullable=True
    )

    product: Mapped[Product] = relationship(back_populates="attribute_values")
    attribute: Mapped[Attribute] = relationship(lazy="selectin")
    catalog_value: Mapped[CatalogValue | None] = relationship(lazy="selectin")


class ProductVariant(UUIDPrimaryKeyMixin, AuditMixin, Base):
    """Combinación concreta de ejes (por ejemplo, negro talla M). El stock se controla aquí."""

    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "combination_key",
            name="uq_product_variants_product_id_combination_key",
        ),
    )

    product_id: Mapped[str] = mapped_column(String(36), ForeignKey("products.id"), index=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True)
    combination_key: Mapped[str] = mapped_column(String(300))
    price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    product: Mapped[Product] = relationship(back_populates="variants")
    axis_values: Mapped[list["VariantAttributeValue"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class VariantAttributeValue(Base):
    """Valor de un eje en una variante (por ejemplo, Color = Negro)."""

    __tablename__ = "variant_attribute_values"

    variant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("product_variants.id"), primary_key=True
    )
    attribute_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("attributes.id"), primary_key=True
    )
    catalog_value_id: Mapped[str] = mapped_column(String(36), ForeignKey("catalog_values.id"))

    attribute: Mapped[Attribute] = relationship(lazy="selectin")
    value: Mapped[CatalogValue] = relationship(lazy="selectin")
