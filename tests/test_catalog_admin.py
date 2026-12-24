import pytest

from app.services.errors import PermissionDenied, ValidationError
from tests.test_catalog_products import (
    _catalog_id,
    _employee,
    _shoes,
    _template,
    _value,
)


def _ropa_product(services, ctx, color_names, size_names, name="Jogger de dama", brand=None):
    template = _template(services, ctx, "Ropa")
    axes = {a.name: a.attribute_id for a in template.attributes if a.is_variant_axis}
    product_id = services.products.create_product(
        ctx, name=name, template_id=template.id, brand_value_id=brand, price=55000
    )
    services.products.generate_variants(
        ctx,
        product_id,
        {
            axes["Color"]: [_value(services, ctx, "color", c) for c in color_names],
            axes["Talla"]: [_value(services, ctx, "talla_ropa", s) for s in size_names],
        },
    )
    return product_id


def test_fijar_valores_al_inicio(services, owner_ctx):
    catalog_id = _catalog_id(services, owner_ctx, "color")
    azul = _value(services, owner_ctx, "color", "Azul")

    services.catalog_admin.set_pinned(owner_ctx, azul, True)
    first = services.catalog_admin.list_values(owner_ctx, catalog_id)[0]
    assert (first.value, first.is_pinned) == ("Azul", True)

    services.catalog_admin.set_pinned(owner_ctx, azul, False)
    assert services.catalog_admin.list_values(owner_ctx, catalog_id)[0].value == "Negro"


def test_ordenar_manualmente(services, owner_ctx):
    catalog_id = _catalog_id(services, owner_ctx, "talla_ropa")
    ids = [v.id for v in services.catalog_admin.list_values(owner_ctx, catalog_id, True)]

    services.catalog_admin.reorder(owner_ctx, catalog_id, list(reversed(ids)))
    after = [v.id for v in services.catalog_admin.list_values(owner_ctx, catalog_id, True)]
    assert after == list(reversed(ids))

    with pytest.raises(ValidationError):
        services.catalog_admin.reorder(owner_ctx, catalog_id, ids[:-1])


def test_ordenar_de_la_a_a_la_z(services, owner_ctx):
    colors = _catalog_id(services, owner_ctx, "color")
    services.catalog_admin.sort_alphabetically(owner_ctx, colors)
    assert services.catalog_admin.list_values(owner_ctx, colors)[0].value == "Amarillo"

    shoe_sizes = _catalog_id(services, owner_ctx, "talla_calzado")
    services.catalog_admin.sort_alphabetically(owner_ctx, shoe_sizes)
    values = [v.value for v in services.catalog_admin.list_values(owner_ctx, shoe_sizes)]
    assert values[0] == "34"
    assert values[-1] == "Única"


def test_renombrar_un_valor(services, owner_ctx):
    _value(services, owner_ctx, "color", "Negro")
    typo = _value(services, owner_ctx, "color", "Negroo")

    with pytest.raises(ValidationError):
        services.catalog_admin.rename_value(owner_ctx, typo, "negro")
    services.catalog_admin.rename_value(owner_ctx, typo, "Negro mate")

    catalog_id = _catalog_id(services, owner_ctx, "color")
    names = [v.value for v in services.catalog_admin.list_values(owner_ctx, catalog_id)]
    assert "Negro mate" in names
    assert "Negroo" not in names


def test_eliminar_un_valor_sin_uso(services, owner_ctx):
    turquesa = _value(services, owner_ctx, "color", "Turquesa")
    services.catalog_admin.delete_value(owner_ctx, turquesa)
    catalog_id = _catalog_id(services, owner_ctx, "color")
    names = [v.value for v in services.catalog_admin.list_values(owner_ctx, catalog_id, True)]
    assert "Turquesa" not in names


def test_un_valor_en_uso_no_se_elimina_y_dice_quien_lo_usa(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    code = services.products.get_product(owner_ctx, product_id).code
    beige = _value(services, owner_ctx, "color", "Beige")

    usage = services.catalog_admin.value_usage(owner_ctx, beige)
    assert usage.in_use
    assert usage.lines[0].code == code

    with pytest.raises(ValidationError) as error:
        services.catalog_admin.delete_value(owner_ctx, beige)
    assert code in str(error.value)


def test_reemplazar_un_color_creado_por_error(services, owner_ctx):
    negro = _value(services, owner_ctx, "color", "Negro")
    negroo = _value(services, owner_ctx, "color", "Negroo")
    product_id = _ropa_product(services, owner_ctx, ["Negroo"], ["M", "L"])

    result = services.catalog_admin.replace_value(owner_ctx, negroo, negro)
    assert result.variants == 2

    detail = services.products.get_product(owner_ctx, product_id)
    assert {dict(v.attributes)["Color"] for v in detail.variants} == {"Negro"}
    assert len(services.products.search(owner_ctx, "negro m")) == 1

    services.catalog_admin.delete_value(owner_ctx, negroo)
    catalog_id = _catalog_id(services, owner_ctx, "color")
    names = [v.value for v in services.catalog_admin.list_values(owner_ctx, catalog_id, True)]
    assert "Negroo" not in names


def test_reemplazo_con_combinacion_repetida_se_bloquea(services, owner_ctx):
    negro = _value(services, owner_ctx, "color", "Negro")
    negroo = _value(services, owner_ctx, "color", "Negroo")
    product_id = _ropa_product(services, owner_ctx, ["Negro", "Negroo"], ["M"])

    with pytest.raises(ValidationError):
        services.catalog_admin.replace_value(owner_ctx, negroo, negro)

    detail = services.products.get_product(owner_ctx, product_id)
    duplicated = next(v for v in detail.variants if dict(v.attributes)["Color"] == "Negroo")
    services.products.delete_variant(owner_ctx, duplicated.id)

    assert services.catalog_admin.replace_value(owner_ctx, negroo, negro).variants == 0
    services.catalog_admin.delete_value(owner_ctx, negroo)


def test_reemplazar_una_marca(services, owner_ctx):
    nike = _value(services, owner_ctx, "marca", "Nike")
    nikee = _value(services, owner_ctx, "marca", "Nikee")
    product_id = _ropa_product(services, owner_ctx, ["Negro"], ["M"], brand=nikee)

    result = services.catalog_admin.replace_value(owner_ctx, nikee, nike)
    assert result.brands == 1
    assert services.products.get_product(owner_ctx, product_id).brand == "Nike"


def test_otro_tipo_de_variante_en_un_producto(services, owner_ctx):
    design_id = services.catalog_admin.create_variant_type(owner_ctx, "Diseño")
    design = next(a for a in services.catalogs.list_attributes(owner_ctx) if a.id == design_id)
    nike = services.catalogs.add_value(owner_ctx, design.catalog_id, "Nike").id
    adidas = services.catalogs.add_value(owner_ctx, design.catalog_id, "Adidas").id

    with pytest.raises(ValidationError):
        services.catalog_admin.create_variant_type(owner_ctx, " diseño ")

    ropa = _template(services, owner_ctx, "Ropa")
    template_id = services.catalog_admin.template_with_extras(owner_ctx, ropa.id, [design_id])
    assert template_id != ropa.id
    # Se reutiliza si ya existe; sin tipos adicionales devuelve la plantilla base
    assert (
        services.catalog_admin.template_with_extras(owner_ctx, ropa.id, [design_id]) == template_id
    )
    assert services.catalog_admin.template_with_extras(owner_ctx, ropa.id, []) == ropa.id

    template = next(t for t in services.templates.list_templates(owner_ctx) if t.id == template_id)
    axes = {a.name: a.attribute_id for a in template.attributes if a.is_variant_axis}
    assert set(axes) == {"Color", "Talla", "Diseño"}

    product_id = services.products.create_product(
        owner_ctx, name="Camiseta estampada de hombre", template_id=template_id, price=40000
    )
    result = services.products.generate_variants(
        owner_ctx,
        product_id,
        {
            axes["Color"]: [_value(services, owner_ctx, "color", c) for c in ("Rojo", "Blanco")],
            axes["Talla"]: [_value(services, owner_ctx, "talla_ropa", s) for s in ("M", "L")],
            axes["Diseño"]: [nike, adidas],
        },
    )
    assert result.created == 8
    assert len(services.products.search(owner_ctx, "nike rojo m")) == 1


def test_el_empleado_no_modifica_catalogos(services, owner_ctx):
    azul = _value(services, owner_ctx, "color", "Azul")
    employee = _employee(services, owner_ctx)
    with pytest.raises(PermissionDenied):
        services.catalog_admin.set_pinned(employee, azul, True)
    with pytest.raises(PermissionDenied):
        services.catalog_admin.delete_value(employee, azul)
    with pytest.raises(PermissionDenied):
        services.catalog_admin.create_variant_type(employee, "Diseño")
