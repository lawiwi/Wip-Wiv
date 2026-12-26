from app.services.quick_entry_parser import AxisSpec, ValueSpec, parse_text


def _axes():
    colors = ("Negro", "Blanco", "Azul", "Azul oscuro", "Beige", "Rojo")
    sizes = ("S", "M", "L", "XL", "XXL", "Única")
    return [
        AxisSpec("color", "Color", tuple(ValueSpec(f"c:{n}", n) for n in colors)),
        AxisSpec("talla", "Talla", tuple(ValueSpec(f"t:{n}", n) for n in sizes)),
    ]


def _shoe_axes():
    return [
        AxisSpec(
            "color",
            "Color",
            tuple(ValueSpec(f"c:{n}", n) for n in ("Beige", "Azul", "Negro")),
        ),
        AxisSpec(
            "talla",
            "Talla de calzado",
            tuple(ValueSpec(f"t:{n}", n) for n in ("35", "36", "40")),
        ),
    ]


def _read(text, axes):
    return [
        (line.quantity, {a.attribute_id: a.text for a in line.assignments}, line.problem)
        for line in parse_text(text, axes)
    ]


def test_lista_de_joggers():
    text = "3 negros L\n1 negro XL\n2 azul M"
    assert _read(text, _axes()) == [
        (3, {"color": "Negro", "talla": "L"}, None),
        (1, {"color": "Negro", "talla": "XL"}, None),
        (2, {"color": "Azul", "talla": "M"}, None),
    ]


def test_talla_unica_y_genero():
    assert _read("3 negra talla única", _axes()) == [
        (3, {"color": "Negro", "talla": "Única"}, None)
    ]


def test_color_de_dos_palabras_y_cantidad_al_final():
    assert _read("azul oscuro M 2", _axes()) == [(2, {"color": "Azul oscuro", "talla": "M"}, None)]


def test_formas_de_escribir_la_cantidad():
    assert _read("x3 rojo s", _axes())[0][0] == 3
    assert _read("3x rojo s", _axes())[0][0] == 3
    assert _read("3 unidades rojo s", _axes())[0][0] == 3


def test_plurales_y_abreviaturas():
    assert _read("2 azules m", _axes())[0][1] == {"color": "Azul", "talla": "M"}
    assert _read("4 neg L", _axes())[0][1] == {"color": "Negro", "talla": "L"}


def test_calzado():
    text = "2 talla 36 color beige\n1 35 beige\n36 azul 2"
    assert _read(text, _shoe_axes()) == [
        (2, {"color": "Beige", "talla": "36"}, None),
        (1, {"color": "Beige", "talla": "35"}, None),
        (2, {"color": "Azul", "talla": "36"}, None),
    ]


def test_un_valor_desconocido_se_propone_como_nuevo():
    line = parse_text("2 rosado S", _axes())[0]
    assert line.ok
    color = next(a for a in line.assignments if a.attribute_id == "color")
    assert color.value_id is None
    assert color.text == "Rosado"


def test_lineas_con_problemas():
    problems = {
        "negro M": "cantidad",
        "3 negro": "Talla",
        "2 negro blanco M": "dos valores",
        "2 rosado turquesa": "No reconozco",
    }
    for text, expected in problems.items():
        line = parse_text(text, _axes())[0]
        assert not line.ok
        assert expected in line.problem


def test_las_lineas_en_blanco_se_ignoran():
    assert len(parse_text("\n  \n3 negro M\n", _axes())) == 1
