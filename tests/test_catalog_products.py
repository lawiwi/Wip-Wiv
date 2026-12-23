import pytest

from app.infrastructure.utils import normalize_text
from app.services.errors import PermissionDenied, ValidationError
from app.services.search_query import tokenize
from app.services.template_service import TemplateAttributeSpec

ASSIGNED = "Asignada123"


def _catalog_id(services, ctx, code):
    return next(c.id for c in services.catalogs.list_catalogs(ctx) if c.code == code)


def _value(services, ctx, catalog_code, text):
    return services.catalogs.add_value(ctx, _catalog_id(services, ctx, catalog_code), text).id


def _template(services, ctx, name_start):
    return next(t for t in services.templates.list_templates(ctx) if t.name.startswith(name_start))


def _attribute_id(services, ctx, code):
    return next(a.id for a in services.catalogs.list_attributes(ctx) if a.code == code)


def _shoes(services, ctx):
    """Tenis New Balance 530: colores beige y azul x tallas 35, 36 y 40 (6 variantes)."""
    template = _template(services, ctx, "Calzado")
    axes = {a.name: a.attribute_id for a in template.attributes if a.is_variant_axis}
    brand = _value(services, ctx, "marca", "New Balance")
    product_id = services.products.create_product(
        ctx,
        name="Tenis New Balance 530 dama",
        template_id=template.id,
        brand_value_id=brand,
        price=280000,
        cost=150000,
    )
    services.products.generate_variants(
        ctx,
        product_id,
        {
            axes["Color"]: [_value(services, ctx, "color", c) for c in ("Beige", "Azul")],
            axes["Talla de calzado"]: [
                _value(services, ctx, "talla_calzado", s) for s in ("35", "36", "40")
            ],
        },
    )
    return product_id


def _employee(services, owner_ctx):
    services.users.create_user(
        owner_ctx,
        username="ana",
        full_name="Ana Pérez",
        password=ASSIGNED,
        role_codes=["employee"],
    )
    location = services.locations.list_active_for_login()[0].id
    return services.auth.login("ana", ASSIGNED, location)


def test_normalizar_texto():
    assert normalize_text("  Café   NEGRO ") == "cafe negro"


def test_tokenizar_ignora_palabras_de_relleno():
    assert tokenize("¿Qué tenis tienes en talla 35 color negro?") == ["tenis", "35", "negro"]


def test_datos_iniciales(services, owner_ctx):
    codes = {c.code for c in services.catalogs.list_catalogs(owner_ctx)}
    assert {"color", "talla_ropa", "talla_calzado", "marca", "material", "origen"} <= codes
    names = {t.name for t in services.templates.list_templates(owner_ctx)}
    assert "Ropa" in names
    assert "Calzado (tenis y zapatos)" in names


def test_valores_de_catalogo_no_se_duplican(services, owner_ctx):
    catalog_id = _catalog_id(services, owner_ctx, "color")
    first = services.catalogs.add_value(owner_ctx, catalog_id, "Turquesa")
    again = services.catalogs.add_value(owner_ctx, catalog_id, "  turquesa ")
    assert first.created is True
    assert again.created is False
    assert again.id == first.id


def test_empleado_consulta_pero_no_modifica(services, owner_ctx):
    employee = _employee(services, owner_ctx)
    assert services.catalogs.list_catalogs(employee)
    with pytest.raises(PermissionDenied):
        services.catalogs.add_value(employee, _catalog_id(services, employee, "color"), "Lila")
    with pytest.raises(PermissionDenied):
        services.products.create_product(
            employee, name="X", template_id=_template(services, employee, "Ropa").id
        )


def test_un_eje_debe_ser_de_tipo_catalogo(services, owner_ctx):
    text_attribute = services.catalogs.create_attribute(owner_ctx, "Observación", "text")
    with pytest.raises(ValidationError):
        services.templates.create_template(
            owner_ctx,
            "Plantilla rara",
            None,
            [TemplateAttributeSpec(text_attribute, is_variant_axis=True)],
        )


def test_generar_variantes_sin_duplicar(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    detail = services.products.get_product(owner_ctx, product_id)
    assert len(detail.variants) == 6

    skus = [v.sku for v in detail.variants]
    assert len(set(skus)) == 6
    assert all(sku.startswith(detail.code) for sku in skus)

    template = _template(services, owner_ctx, "Calzado")
    axes = {a.name: a.attribute_id for a in template.attributes if a.is_variant_axis}
    again = services.products.generate_variants(
        owner_ctx,
        product_id,
        {
            axes["Color"]: [_value(services, owner_ctx, "color", "Beige")],
            axes["Talla de calzado"]: [_value(services, owner_ctx, "talla_calzado", "35")],
        },
    )
    assert (again.created, again.skipped) == (0, 1)


def test_plantilla_sin_ejes_crea_una_variante(services, owner_ctx):
    template_id = services.templates.create_template(owner_ctx, "Sin variantes", None, [])
    product_id = services.products.create_product(
        owner_ctx, name="Llavero", template_id=template_id, price=5000
    )
    assert len(services.products.get_product(owner_ctx, product_id).variants) == 1


def test_propiedad_informativa_obligatoria(services, owner_ctx):
    template_id = services.templates.create_template(
        owner_ctx,
        "Con origen",
        None,
        [
            TemplateAttributeSpec(_attribute_id(services, owner_ctx, "color"), True, True),
            TemplateAttributeSpec(_attribute_id(services, owner_ctx, "origen"), False, True),
        ],
    )
    with pytest.raises(ValidationError):
        services.products.create_product(owner_ctx, name="Gorra", template_id=template_id)

    origin_attribute = _attribute_id(services, owner_ctx, "origen")
    product_id = services.products.create_product(
        owner_ctx,
        name="Gorra",
        template_id=template_id,
        attribute_values={origin_attribute: _value(services, owner_ctx, "origen", "Nacional")},
    )
    detail = services.products.get_product(owner_ctx, product_id)
    assert detail.attributes == (("Origen", "Nacional"),)


def test_busqueda_como_pregunta_de_cliente(services, owner_ctx):
    _shoes(services, owner_ctx)

    exact = services.products.search(owner_ctx, "tenis talla 35 color beige")
    assert len(exact) == 1
    assert exact[0].attributes == (("Color", "Beige"), ("Talla de calzado", "35"))
    assert exact[0].price == 280000

    assert len(services.products.search(owner_ctx, "talla 35")) == 2
    assert len(services.products.search(owner_ctx, "newbalance 530")) == 6
    assert len(services.products.search(owner_ctx, "azules")) == 3
    assert services.products.search(owner_ctx, "talla 44") == []


def test_codigos_de_barras_por_producto(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    detail = services.products.get_product(owner_ctx, product_id)
    other_id = services.products.create_product(
        owner_ctx, name="Camiseta básica", template_id=_template(services, owner_ctx, "Ropa").id
    )

    # El código automático es el del producto y devuelve todas sus variantes
    assert len(services.products.search(owner_ctx, detail.code)) == 6

    # Código adicional (por ejemplo, el del fabricante)
    services.products.add_barcode(owner_ctx, product_id, "7701234567890")
    with pytest.raises(ValidationError):
        services.products.add_barcode(owner_ctx, other_id, "7701234567890")
    with pytest.raises(ValidationError):
        services.products.add_barcode(owner_ctx, other_id, detail.code)

    found = services.products.search(owner_ctx, "7701234567890")
    assert len(found) == 6
    assert {r.product_id for r in found} == {product_id}
    assert services.products.get_product(owner_ctx, product_id).barcodes == ("7701234567890",)

    services.products.remove_barcode(owner_ctx, "7701234567890")
    assert services.products.search(owner_ctx, "7701234567890") == []


def test_empleado_no_ve_costos(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    employee = _employee(services, owner_ctx)

    owner_view = services.products.get_product(owner_ctx, product_id)
    employee_view = services.products.get_product(employee, product_id)
    assert owner_view.cost == 150000
    assert owner_view.variants[0].cost == 150000
    assert employee_view.cost is None
    assert employee_view.variants[0].cost is None
    assert employee_view.price == 280000


def test_producto_archivado_no_aparece_en_la_busqueda(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    services.products.set_active(owner_ctx, product_id, False)
    assert services.products.search(owner_ctx, "new balance") == []
