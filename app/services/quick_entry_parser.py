"""Interpreta listas de mercancía escritas como texto.

Ejemplos de líneas: «3 negros L», «1 negro XL», «3 negra talla única»,
«2 talla 36 color beige», «1 nike roja talla m».
"""

import re
from dataclasses import dataclass

from app.infrastructure.utils import normalize_text

TOKEN_RE = re.compile(r"[a-z0-9]+")
_COUNT_X_AFTER = re.compile(r"(?<![a-z0-9])(\d+)\s*x(?![a-z0-9])")  # 3x
_COUNT_X_BEFORE = re.compile(r"(?<![a-z0-9])x\s*(\d+)(?![a-z0-9])")  # x3
NOISE = frozenset(
    {
        "talla",
        "tallas",
        "color",
        "colores",
        "de",
        "del",
        "en",
        "x",
        "und",
        "unds",
        "unid",
        "unidad",
        "unidades",
        "ud",
        "uds",
        "par",
        "pares",
    }
)


@dataclass(frozen=True)
class ValueSpec:
    id: str
    value: str


@dataclass(frozen=True)
class AxisSpec:
    attribute_id: str
    name: str
    values: tuple[ValueSpec, ...]


@dataclass(frozen=True)
class Assignment:
    attribute_id: str
    value_id: str | None  # None: valor nuevo que se creará
    text: str


@dataclass(frozen=True)
class ParsedLine:
    raw: str
    quantity: int | None
    assignments: tuple[Assignment, ...]
    problem: str | None

    @property
    def ok(self) -> bool:
        return self.problem is None


_Entry = tuple[AxisSpec, ValueSpec, str]


def _forms(word: str) -> set[str]:
    """Plural/singular y femenino/masculino: negros -> negro, negra, unico -> unica."""
    forms = {word}
    if len(word) > 3 and word.endswith("es"):
        forms.add(word[:-2])
    if len(word) > 3 and word.endswith("s"):
        forms.add(word[:-1])
    for form in list(forms):
        if len(form) > 2 and form[-1] in "ao":
            forms.add(form[:-1] + ("o" if form[-1] == "a" else "a"))
    return forms


def _matches(phrase: str, entries: list[_Entry]) -> list[tuple[AxisSpec, ValueSpec]]:
    forms = _forms(phrase) if " " not in phrase else {phrase}
    exact = [(axis, value) for axis, value, normalized in entries if normalized in forms]
    if exact:
        return exact
    if " " not in phrase and len(phrase) >= 3 and not phrase.isdigit():
        prefix = [
            (axis, value) for axis, value, normalized in entries if normalized.startswith(phrase)
        ]
        if len(prefix) == 1:
            return prefix
    return []


def _new_value_text(word: str, axis: AxisSpec) -> str:
    if axis.name.lower().startswith("talla") or any(char.isdigit() for char in word):
        return word.upper()
    return word.capitalize()


def _interpret(
    raw: str,
    tokens: list[str],
    quantity_index: int | None,
    entries: list[_Entry],
    axes: list[AxisSpec],
) -> tuple[ParsedLine, tuple[bool, int, int]]:
    quantity = int(tokens[quantity_index]) if quantity_index is not None else None
    rest = [t for i, t in enumerate(tokens) if i != quantity_index and t not in NOISE]

    assigned: dict[str, Assignment] = {}
    unresolved: list[str] = []
    problem: str | None = None

    position = 0
    while position < len(rest):
        for size in (3, 2, 1):
            words = rest[position : position + size]
            if len(words) < size:
                continue
            matches = _matches(" ".join(words), entries)
            if not matches:
                continue
            free = [(axis, value) for axis, value in matches if axis.attribute_id not in assigned]
            if len(free) == 1:
                axis, value = free[0]
                assigned[axis.attribute_id] = Assignment(axis.attribute_id, value.id, value.value)
            elif len(free) > 1:
                problem = problem or f"«{' '.join(words)}» sirve para más de un tipo de variante"
            else:
                problem = problem or f"Hay dos valores de {matches[0][0].name}"
            position += size
            break
        else:
            unresolved.append(rest[position])
            position += 1

    missing = [axis for axis in axes if axis.attribute_id not in assigned]
    new_values = 0
    if problem is None and len(unresolved) == 1 and len(missing) == 1:
        axis = missing[0]
        assigned[axis.attribute_id] = Assignment(
            axis.attribute_id, None, _new_value_text(unresolved[0], axis)
        )
        unresolved, missing, new_values = [], [], 1

    if problem is None:
        if unresolved:
            problem = "No reconozco: " + ", ".join(unresolved)
        elif missing:
            problem = "Falta: " + ", ".join(axis.name for axis in missing)
        elif quantity is None or quantity <= 0:
            problem = "Falta la cantidad"

    line = ParsedLine(raw.strip(), quantity, tuple(assigned.values()), problem)
    return line, (problem is not None, len(unresolved) + len(missing), new_values)


def parse_line(raw: str, entries: list[_Entry], axes: list[AxisSpec]) -> ParsedLine | None:
    text = normalize_text(raw)
    text = _COUNT_X_AFTER.sub(r" \1 ", text)
    text = _COUNT_X_BEFORE.sub(r" \1 ", text)
    tokens = TOKEN_RE.findall(text)
    if not tokens:
        return None

    # La cantidad es el primer o el último número de la línea; se elige la lectura
    # que explica mejor el resto (así "36 beige 2" se entiende como talla 36, cantidad 2).
    candidates: list[int | None] = []
    if tokens[0].isdigit():
        candidates.append(0)
    if len(tokens) > 1 and tokens[-1].isdigit():
        candidates.append(len(tokens) - 1)
    if not candidates:
        candidates.append(None)

    best: tuple[ParsedLine, tuple[bool, int, int]] | None = None
    for index in candidates:
        result = _interpret(raw, tokens, index, entries, axes)
        if best is None or result[1] < best[1]:
            best = result
    assert best is not None
    return best[0]


def parse_text(text: str, axes: list[AxisSpec]) -> list[ParsedLine]:
    """Una línea por variante. Las líneas en blanco se ignoran."""
    entries: list[_Entry] = [
        (axis, value, normalize_text(value.value)) for axis in axes for value in axis.values
    ]
    lines = []
    for raw in (text or "").splitlines():
        parsed = parse_line(raw, entries, axes)
        if parsed is not None:
            lines.append(parsed)
    return lines
