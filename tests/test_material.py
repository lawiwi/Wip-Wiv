from tests.test_catalog_products import _attribute_id, _template, _value


def _joggers(services, ctx):
    """Dos productos: uno de algodón perchado (recto) y uno de bioto (entubado)."""
    template = _template(services, ctx, "Ropa")
    axes = {a.name: a.attribute_id for a in template.attributes if a.is_variant_axis}
    material = _attribute_id(services, ctx, "material")
    ids = {}
    for name, material_name in (
        ("Jogger de dama recto", "Algodón perchado"),
        ("Jogger de dama entubado", "Bioto"),
    ):
        product_id = services.products.create_product(
            ctx,
            name=name,
            template_id=template.id,
            price=55000,
            attribute_values={material: _value(services, ctx, "material", material_name)},
        )
        services.products.generate_variants(
            ctx,
            product_id,
            {
                axes["Color"]: [_value(services, ctx, "color", "Negro")],
                axes["Talla"]: [_value(services, ctx, "talla_ropa", s) for s in ("M", "L")],
            },
        )
        ids[material_name] = product_id
    return ids


def test_buscar_por_material_como_propiedad_del_producto(services, owner_ctx):
    ids = _joggers(services, owner_ctx)

    found = services.products.search(owner_ctx, "algodon")
    assert len(found) == 2
    assert {r.product_id for r in found} == {ids["Algodón perchado"]}

    assert len(services.products.search(owner_ctx, "bioto negro m")) == 1
    assert len(services.products.search(owner_ctx, "perchado l")) == 1
    assert len(services.products.search(owner_ctx, "jogger entubado")) == 2


def test_material_como_variante_del_mismo_producto(services, owner_ctx):
    material = _attribute_id(services, owner_ctx, "material")
    ropa = _template(services, owner_ctx, "Ropa")
    template_id = services.catalog_admin.template_with_extras(owner_ctx, ropa.id, [material])
    assert template_id != ropa.id

    template = next(t for t in services.templates.list_templates(owner_ctx) if t.id == template_id)
    axes = {a.name: a.attribute_id for a in template.attributes if a.is_variant_axis}
    informative = [a.name for a in template.attributes if not a.is_variant_axis]
    assert set(axes) == {"Color", "Talla", "Material"}
    assert "Material" not in informative

    product_id = services.products.create_product(
        owner_ctx, name="Jogger de dama bota recta", template_id=template_id, price=55000
    )
    result = services.products.generate_variants(
        owner_ctx,
        product_id,
        {
            axes["Color"]: [_value(services, owner_ctx, "color", "Negro")],
            axes["Talla"]: [_value(services, owner_ctx, "talla_ropa", "M")],
            axes["Material"]: [
                _value(services, owner_ctx, "material", "Algodón perchado"),
                _value(services, owner_ctx, "material", "Bioto"),
            ],
        },
    )
    assert result.created == 2
    assert len(services.products.search(owner_ctx, "bioto negro m")) == 1
    assert len(services.products.search(owner_ctx, "jogger")) == 2
