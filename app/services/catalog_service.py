"""Catálogos reutilizables (colores, tallas, marcas...) y propiedades de producto."""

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
from app.infrastructure.database import session_scope
from app.infrastructure.utils import normalize_text
from app.repositories import catalog_repository as repo
from app.services.audit_service import record_event
from app.services.errors import NotFoundError, ValidationError
from app.services.session import SessionContext
from app.services.validation import clean_name

DATA_TYPES = ("text", "int", "decimal", "bool", "date", "catalog")
CATALOG_CODE_RE = re.compile(r"^[a-z0-9_]{2,40}$")

# código: (nombre, valores iniciales)
DEFAULT_CATALOGS: dict[str, tuple[str, list[str]]] = {
    "color": (
        "Color",
        [
            "Negro",
            "Blanco",
            "Gris",
            "Azul",
            "Azul oscuro",
            "Rojo",
            "Vino",
            "Verde",
            "Amarillo",
            "Naranja",
            "Rosado",
            "Morado",
            "Beige",
            "Café",
            "Crema",
            "Multicolor",
        ],
    ),
    "talla_ropa": ("Talla de ropa", ["XS", "S", "M", "L", "XL", "XXL", "Única"]),
    "talla_calzado": ("Talla de calzado", [str(n) for n in range(34, 46)] + ["Única"]),
    "marca": ("Marca", []),
    "material": ("Material", ["Algodón", "Poliéster", "Cuero", "Jean", "Sintético"]),
    "origen": ("Origen", ["Nacional", "Importado"]),
}

# (código, nombre, tipo, código del catálogo)
DEFAULT_ATTRIBUTES: list[tuple[str, str, str, str | None]] = [
    ("color", "Color", "catalog", "color"),
    ("talla", "Talla", "catalog", "talla_ropa"),
    ("talla_calzado", "Talla de calzado", "catalog", "talla_calzado"),
    ("material", "Material", "catalog", "material"),
    ("origen", "Origen", "catalog", "origen"),
]

# (nombre, descripción, [(propiedad, es_eje, es_obligatoria)])
DEFAULT_TEMPLATES: list[tuple[str, str, list[tuple[str, bool, bool]]]] = [
    (
        "Ropa",
        "Prendas de vestir",
        [
            ("color", True, True),
            ("talla", True, True),
            ("material", False, False),
            ("origen", False, False),
        ],
    ),
    (
        "Calzado (tenis y zapatos)",
        "Tenis, zapatos y sandalias",
        [
            ("color", True, True),
            ("talla_calzado", True, True),
            ("material", False, False),
            ("origen", False, False),
        ],
    ),
    (
        "Accesorios",
        "Gorras, bolsos, cinturones y similares",
        [("color", True, True), ("material", False, False)],
    ),
]


def seed_default_catalogs(session: Session) -> None:
    """Crea catálogos, propiedades y plantillas iniciales, solo si todavía no existe ninguno."""
    if repo.count_catalogs(session) > 0:
        return

    catalogs: dict[str, Catalog] = {}
    for code, (name, values) in DEFAULT_CATALOGS.items():
        catalog = Catalog(code=code, name=name)
        session.add(catalog)
        session.flush()
        catalogs[code] = catalog
        for order, text in enumerate(values):
            session.add(
                CatalogValue(
                    catalog_id=catalog.id,
                    value=text,
                    value_normalized=normalize_text(text),
                    sort_order=order,
                )
            )

    attributes: dict[str, Attribute] = {}
    for code, name, data_type, catalog_code in DEFAULT_ATTRIBUTES:
        attribute = Attribute(
            code=code,
            name=name,
            data_type=data_type,
            catalog_id=catalogs[catalog_code].id if catalog_code else None,
        )
        session.add(attribute)
        attributes[code] = attribute
    session.flush()

    for name, description, specs in DEFAULT_TEMPLATES:
        template = ProductTemplate(
            name=name, name_normalized=normalize_text(name), description=description
        )
        template.attributes = [
            TemplateAttribute(
                attribute_id=attributes[code].id,
                is_variant_axis=is_axis,
                is_required=is_required,
                sort_order=order,
            )
            for order, (code, is_axis, is_required) in enumerate(specs)
        ]
        session.add(template)
    session.flush()


@dataclass(frozen=True)
class CatalogInfo:
    id: str
    code: str
    name: str


@dataclass(frozen=True)
class ValueInfo:
    id: str
    value: str
    is_active: bool


@dataclass(frozen=True)
class ValueResult:
    id: str
    created: bool


@dataclass(frozen=True)
class AttributeInfo:
    id: str
    code: str
    name: str
    data_type: str
    catalog_id: str | None


class CatalogService:
    def __init__(self, factory: sessionmaker[Session]) -> None:
        self._factory = factory

    def seed_defaults(self) -> None:
        with session_scope(self._factory) as session:
            seed_default_catalogs(session)

    def list_catalogs(self, ctx: SessionContext) -> list[CatalogInfo]:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return [CatalogInfo(c.id, c.code, c.name) for c in repo.list_catalogs(session)]

    def list_values(
        self, ctx: SessionContext, catalog_id: str, include_inactive: bool = False
    ) -> list[ValueInfo]:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return [
                ValueInfo(v.id, v.value, v.is_active)
                for v in repo.list_values(session, catalog_id, include_inactive)
            ]

    def add_value(self, ctx: SessionContext, catalog_id: str, value: str) -> ValueResult:
        """Agrega un valor. Si ya existe (sin importar mayúsculas, tildes o espacios),
        devuelve el existente en lugar de duplicarlo."""
        ctx.require("products.edit")
        text = clean_name(value, "El valor", 80)
        normalized = normalize_text(text)
        with session_scope(self._factory) as session:
            if repo.get_catalog(session, catalog_id) is None:
                raise NotFoundError("El catálogo no existe.")
            existing = repo.get_value_by_normalized(session, catalog_id, normalized)
            if existing is not None:
                if not existing.is_active:
                    existing.is_active = True
                return ValueResult(existing.id, False)

            new_value = CatalogValue(
                catalog_id=catalog_id,
                value=text,
                value_normalized=normalized,
                sort_order=repo.next_sort_order(session, catalog_id),
                created_by=ctx.user_id,
            )
            session.add(new_value)
            session.flush()
            record_event(
                session,
                "catalogs.value_added",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog_value",
                entity_id=new_value.id,
                details={"catalog_id": catalog_id, "value": text},
            )
            return ValueResult(new_value.id, True)

    def set_value_active(self, ctx: SessionContext, value_id: str, active: bool) -> None:
        ctx.require("products.edit")
        with session_scope(self._factory) as session:
            value = repo.get_value(session, value_id)
            if value is None:
                raise NotFoundError("El valor no existe.")
            value.is_active = active
            record_event(
                session,
                "catalogs.value_activated" if active else "catalogs.value_deactivated",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog_value",
                entity_id=value.id,
            )

    def create_catalog(self, ctx: SessionContext, code: str, name: str) -> str:
        ctx.require("products.edit")
        code = (code or "").strip().lower()
        if not CATALOG_CODE_RE.match(code):
            raise ValidationError(
                "El código del catálogo debe tener de 2 a 40 letras minúsculas, números o _."
            )
        name = clean_name(name, "El nombre del catálogo", 80)
        with session_scope(self._factory) as session:
            if repo.get_catalog_by_code(session, code) is not None:
                raise ValidationError("Ya existe un catálogo con ese código.")
            catalog = Catalog(code=code, name=name, created_by=ctx.user_id)
            session.add(catalog)
            session.flush()
            record_event(
                session,
                "catalogs.created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="catalog",
                entity_id=catalog.id,
                details={"code": code, "name": name},
            )
            return catalog.id

    def list_attributes(self, ctx: SessionContext) -> list[AttributeInfo]:
        ctx.require("products.view")
        with session_scope(self._factory) as session:
            return [
                AttributeInfo(a.id, a.code, a.name, a.data_type, a.catalog_id)
                for a in repo.list_attributes(session)
            ]

    def create_attribute(
        self,
        ctx: SessionContext,
        name: str,
        data_type: str,
        catalog_id: str | None = None,
    ) -> str:
        ctx.require("products.edit")
        name = clean_name(name, "El nombre de la propiedad", 80)
        if data_type not in DATA_TYPES:
            raise ValidationError("El tipo de propiedad no es válido.")
        if data_type == "catalog" and not catalog_id:
            raise ValidationError("Una propiedad de tipo catálogo necesita un catálogo.")
        if data_type != "catalog" and catalog_id:
            raise ValidationError("Solo las propiedades de tipo catálogo usan un catálogo.")

        with session_scope(self._factory) as session:
            if catalog_id and repo.get_catalog(session, catalog_id) is None:
                raise NotFoundError("El catálogo no existe.")
            base = re.sub(r"[^a-z0-9]+", "_", normalize_text(name)).strip("_") or "propiedad"
            code, counter = base, 2
            while repo.get_attribute_by_code(session, code) is not None:
                code = f"{base}_{counter}"
                counter += 1
            attribute = Attribute(
                code=code,
                name=name,
                data_type=data_type,
                catalog_id=catalog_id,
                created_by=ctx.user_id,
            )
            session.add(attribute)
            session.flush()
            record_event(
                session,
                "attributes.created",
                user_id=ctx.user_id,
                location_id=ctx.location_id,
                entity_type="attribute",
                entity_id=attribute.id,
                details={"code": code, "name": name, "data_type": data_type},
            )
            return attribute.id
