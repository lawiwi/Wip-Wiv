import pytest

from app.services.errors import PermissionDenied, ValidationError
from tests.test_catalog_products import _catalog_id, _employee, _template

LIST = "3 negros L\n1 negro XL\n2 azul M"


def _jogger(services, ctx):
    return services.products.create_product(
        ctx,
        name="Jogger de dama bota recta",
        template_id=_template(services, ctx, "Ropa").id,
        price=55000,
    )


def test_vista_previa(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)
    preview = services.quick_entry.preview(owner_ctx, product_id, LIST)
    assert preview.valid
    assert preview.total_quantity == 6
    assert preview.new_values == ()
    assert [name for _, name in preview.axes] == ["Color", "Talla"]


def test_un_color_que_ya_existe_no_es_nuevo(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)
    preview = services.quick_entry.preview(owner_ctx, product_id, "2 rosado M")
    assert preview.valid
    assert preview.new_values == ()


def test_crear_variantes_desde_el_texto(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)

    result = services.quick_entry.apply(owner_ctx, product_id, LIST)
    assert (result.created, result.existing, result.total_quantity) == (3, 0, 6)
    assert len(services.products.get_product(owner_ctx, product_id).variants) == 3
    assert len(services.products.search(owner_ctx, "negro xl")) == 1

    again = services.quick_entry.apply(owner_ctx, product_id, LIST)
    assert (again.created, again.existing) == (0, 3)


def test_las_lineas_repetidas_cuentan_una_sola_variante(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)
    result = services.quick_entry.apply(owner_ctx, product_id, "2 negro L\n1 negro L")
    assert (result.created, result.total_quantity) == (1, 3)


def test_los_valores_nuevos_se_crean(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)
    preview = services.quick_entry.preview(owner_ctx, product_id, "2 turquesa M")
    assert preview.valid
    assert preview.new_values == (("Color", "Turquesa"),)

    result = services.quick_entry.apply(owner_ctx, product_id, "2 turquesa M")
    assert result.new_values == 1
    colors = _catalog_id(services, owner_ctx, "color")
    names = [v.value for v in services.catalog_admin.list_values(owner_ctx, colors)]
    assert "Turquesa" in names


def test_si_hay_lineas_con_problemas_no_se_crea_nada(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)
    with pytest.raises(ValidationError):
        services.quick_entry.apply(owner_ctx, product_id, "3 negros L\nnegro M")
    assert services.products.get_product(owner_ctx, product_id).variants == ()


def test_el_empleado_ve_la_vista_previa_pero_no_crea(services, owner_ctx):
    product_id = _jogger(services, owner_ctx)
    employee = _employee(services, owner_ctx)
    assert services.quick_entry.preview(employee, product_id, LIST).valid
    with pytest.raises(PermissionDenied):
        services.quick_entry.apply(employee, product_id, LIST)
