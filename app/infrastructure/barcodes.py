"""Imagen de códigos de barras (Code128) para imprimir."""

import io

from barcode import Code128
from barcode.writer import SVGWriter


def barcode_svg(value: str) -> bytes:
    """Código Code128 como imagen vectorial SVG (sin texto; el texto lo pone quien imprime)."""
    buffer = io.BytesIO()
    options = {"module_height": 12.0, "quiet_zone": 3.0, "write_text": False}
    Code128(value, writer=SVGWriter()).write(buffer, options)
    return buffer.getvalue()
