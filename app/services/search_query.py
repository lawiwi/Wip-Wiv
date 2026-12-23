"""Interpreta lo que se escribe en el buscador: palabras, colores, tallas y filtros de precio.

Ejemplos: "negro 35", "tenis beige <300k", "45k", "30k-50k", "hasta 50 mil", "$45.000".
"""

import re
from dataclasses import dataclass

from app.infrastructure.utils import normalize_text

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    {
        "talla",
        "tallas",
        "color",
        "colores",
        "de",
        "del",
        "la",
        "las",
        "el",
        "los",
        "en",
        "para",
        "con",
        "y",
        "que",
        "tienes",
        "tiene",
        "hay",
        "un",
        "una",
        "me",
        "dame",
        "quiero",
    }
)
MAX_WORDS = frozenset({"hasta", "maximo", "max", "menos"})
MIN_WORDS = frozenset({"desde", "minimo", "min", "mas"})
FILLER_WORDS = frozenset({"de", "que"})

_K_RE = re.compile(r"^\$?(\d+(?:[.,]\d+)?)(?:k|mil)$")
_MONEY_RE = re.compile(r"^\$(\d[\d.,]*)$")
_DOTTED_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_PLAIN_RE = re.compile(r"^\d+(?:[.,]\d+)?$")


@dataclass(frozen=True)
class ParsedQuery:
    tokens: list[str]
    price_min: int | None
    price_max: int | None


def tokenize(query: str) -> list[str]:
    """Palabras útiles: sin tildes ni mayúsculas, sin palabras de relleno."""
    return [t for t in TOKEN_RE.findall(normalize_text(query)) if t not in STOPWORDS]


def _number(text: str) -> float:
    return float(text.replace(",", "."))


def parse_amount(word: str) -> int | None:
    """Reconoce 45k, 45mil, $45000 y 45.000. Un número simple (35, 45000) no es un precio."""
    match = _K_RE.match(word)
    if match:
        return round(_number(match.group(1)) * 1000)
    match = _MONEY_RE.match(word)
    if match:
        return int(re.sub(r"[.,]", "", match.group(1)))
    if _DOTTED_RE.match(word):
        return int(word.replace(".", ""))
    return None


def _amount_at(words: list[str], index: int) -> tuple[int | None, int]:
    """Monto que empieza en words[index] y cuántas palabras ocupa ("45 mil" ocupa 2)."""
    word = words[index]
    if _PLAIN_RE.match(word) and index + 1 < len(words) and words[index + 1] == "mil":
        return round(_number(word) * 1000), 2
    return parse_amount(word), 1


def _parse_range(word: str) -> tuple[int, int] | None:
    """30k-50k o 30-50k."""
    if "-" not in word:
        return None
    left, _, right = word.partition("-")
    high = parse_amount(right)
    if high is None:
        return None
    low = parse_amount(left)
    if low is None and _PLAIN_RE.match(left) and _K_RE.match(right):
        low = round(_number(left) * 1000)
    if low is None:
        return None
    return min(low, high), max(low, high)


def parse_query(query: str) -> ParsedQuery:
    words = normalize_text(query).split()
    leftovers: list[str] = []
    price_min: int | None = None
    price_max: int | None = None
    index = 0

    while index < len(words):
        word = words[index]

        price_range = _parse_range(word)
        if price_range is not None:
            price_min, price_max = price_range
            index += 1
            continue

        if word in MAX_WORDS or word in MIN_WORDS:
            ahead = index + 1
            while ahead < len(words) and words[ahead] in FILLER_WORDS:
                ahead += 1
            if ahead < len(words):
                amount, used = _amount_at(words, ahead)
                if amount is not None:
                    if word in MAX_WORDS:
                        price_max = amount
                    else:
                        price_min = amount
                    index = ahead + used
                    continue
            index += 1
            continue

        symbol = next((s for s in ("<=", ">=", "<", ">") if word.startswith(s)), None)
        if symbol:
            rest = word[len(symbol) :]
            probe = ([rest] if rest else []) + words[index + 1 :]
            amount, used = _amount_at(probe, 0) if probe else (None, 0)
            if amount is not None:
                if symbol.startswith("<"):
                    price_max = amount
                else:
                    price_min = amount
                index += used if rest else used + 1
                continue

        amount, used = _amount_at(words, index)
        if amount is not None:
            price_min = price_max = amount
            index += used
            continue

        leftovers.append(word)
        index += 1

    return ParsedQuery(tokenize(" ".join(leftovers)), price_min, price_max)
