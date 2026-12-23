import pytest

from app.infrastructure.barcodes import barcode_svg
from app.repositories import product_repository
from app.services.errors import PermissionDenied, ValidationError
from tests.test_catalog_products import _employee, _shoes


def test_imagen_del_codigo_de_barras():
    svg = barcode_svg("P00001")
    assert b"<svg" in svg


def test_eliminar_variante_creada_por_error(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    target = services.products.get_product(owner_ctx, product_id).variants[0]

    services.products.delete_variant(owner_ctx, target.id)

    after = services.products.get_product(owner_ctx, product_id)
    assert len(after.variants) == 5
    assert target.sku not in {v.sku for v in after.variants}


def test_solo_quien_puede_archivar_elimina_variantes(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    variant = services.products.get_product(owner_ctx, product_id).variants[0]
    employee = _employee(services, owner_ctx)
    with pytest.raises(PermissionDenied):
        services.products.delete_variant(employee, variant.id)


def test_variante_con_existencias_no_se_elimina(services, owner_ctx, monkeypatch):
    product_id = _shoes(services, owner_ctx)
    variant = services.products.get_product(owner_ctx, product_id).variants[0]

    # Simula la regla del inventario (Entrega 4): la variante tiene movimientos registrados
    monkeypatch.setattr(product_repository, "variant_has_stock_records", lambda s, v: True)
    with pytest.raises(ValidationError):
        services.products.delete_variant(owner_ctx, variant.id)

    # Sí se puede desactivar
    services.products.set_variant_active(owner_ctx, variant.id, False)


def test_costo_por_variante(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    variants = services.products.get_product(owner_ctx, product_id).variants
    target = variants[0]

    services.products.set_variant_cost(owner_ctx, target.id, 170000)
    after = services.products.get_product(owner_ctx, product_id)
    assert next(v for v in after.variants if v.id == target.id).cost == 170000
    assert all(v.cost == 150000 for v in after.variants if v.id != target.id)

    services.products.set_variant_cost(owner_ctx, target.id, None)
    again = services.products.get_product(owner_ctx, product_id)
    assert next(v for v in again.variants if v.id == target.id).cost == 150000


def test_costo_por_variante_exige_permiso_de_costos(services, owner_ctx):
    product_id = _shoes(services, owner_ctx)
    variant = services.products.get_product(owner_ctx, product_id).variants[0]
    employee = _employee(services, owner_ctx)
    with pytest.raises(PermissionDenied):
        services.products.set_variant_cost(employee, variant.id, 1000)


def test_resumen_muestra_el_costo_solo_con_permiso(services, owner_ctx):
    _shoes(services, owner_ctx)
    employee = _employee(services, owner_ctx)
    assert services.products.list_products(owner_ctx)[0].cost == 150000
    assert services.products.list_products(employee)[0].cost is None
