import pytest

from app.services.search_query import parse_query
from tests.test_catalog_products import _shoes


@pytest.mark.parametrize(
    ("text", "tokens", "price_min", "price_max"),
    [
        ("Negro 35", ["negro", "35"], None, None),
        ("negro 35 45k", ["negro", "35"], 45000, 45000),
        ("tenis <50k", ["tenis"], None, 50000),
        ("tenis < 50k", ["tenis"], None, 50000),
        ("camiseta >30 mil", ["camiseta"], 30000, None),
        ("hasta 50k jogger", ["jogger"], None, 50000),
        ("menos de 50 mil", [], None, 50000),
        ("desde 30k", [], 30000, None),
        ("30k-50k negro", ["negro"], 30000, 50000),
        ("30-50k", [], 30000, 50000),
        ("$45.000", [], 45000, 45000),
        ("45 mil", [], 45000, 45000),
        ("1,5k", [], 1500, 1500),
    ],
)
def test_interpreta_la_busqueda(text, tokens, price_min, price_max):
    parsed = parse_query(text)
    assert (parsed.tokens, parsed.price_min, parsed.price_max) == (tokens, price_min, price_max)


def test_color_y_talla_en_cualquier_orden(services, owner_ctx):
    _shoes(services, owner_ctx)
    assert len(services.products.search(owner_ctx, "beige 35")) == 1
    assert len(services.products.search(owner_ctx, "35 beige")) == 1
    assert len(services.products.search(owner_ctx, "BEIGE 35")) == 1


def test_filtro_de_precio(services, owner_ctx):
    _shoes(services, owner_ctx)  # todas las variantes cuestan 280.000
    search = services.products.search

    assert len(search(owner_ctx, "280k")) == 6
    assert len(search(owner_ctx, "280 mil")) == 6
    assert len(search(owner_ctx, "$280.000")) == 6
    assert len(search(owner_ctx, "<300k")) == 6
    assert len(search(owner_ctx, "beige 35 <300k")) == 1
    assert search(owner_ctx, ">300k") == []
    assert search(owner_ctx, "100k-200k") == []
    assert search(owner_ctx, "hasta 200k") == []


def test_precio_propio_de_una_variante(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    detail = services.products.get_product(owner_ctx, product_id)
    target = next(
        v
        for v in detail.variants
        if v.attributes == (("Color", "Beige"), ("Talla de calzado", "35"))
    )

    services.products.set_variant_price(owner_ctx, target.id, 200000)
    assert [r.sku for r in services.products.search(owner_ctx, "<250k")] == [target.sku]

    services.products.set_variant_price(owner_ctx, target.id, None)
    assert services.products.search(owner_ctx, "<250k") == []


def test_variante_inactiva_no_aparece(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    detail = services.products.get_product(owner_ctx, product_id)
    target = next(
        v
        for v in detail.variants
        if v.attributes == (("Color", "Beige"), ("Talla de calzado", "35"))
    )
    services.products.set_variant_active(owner_ctx, target.id, False)
    assert services.products.search(owner_ctx, "beige 35") == []


def test_actualizar_producto_conserva_el_costo(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    services.products.update_product(owner_ctx, product_id, name="Tenis NB 530 mujer", price=300000)
    detail = services.products.get_product(owner_ctx, product_id)
    assert detail.name == "Tenis NB 530 mujer"
    assert detail.price == 300000
    assert detail.cost == 150000
