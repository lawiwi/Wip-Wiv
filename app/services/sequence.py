"""Contadores de numeración (códigos de producto, y más adelante comprobantes)."""

from sqlalchemy.orm import Session

from app.domain.products import NumberSequence


def next_number(session: Session, name: str) -> int:
    """Siguiente número de la secuencia. Va dentro de la transacción de quien lo usa."""
    sequence = session.get(NumberSequence, name)
    if sequence is None:
        sequence = NumberSequence(name=name, last_value=0)
        session.add(sequence)
        session.flush()
    sequence.last_value += 1
    session.flush()
    return sequence.last_value
