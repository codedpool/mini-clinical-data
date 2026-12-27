"""Generic drug names. Known codes come from rules/drugs.csv; new ones are read from the text."""

import re
from typing import NamedTuple

from clinical_platform.rules import drug_ingredients

_LEADING = re.compile(
    r"^(NDA\d+|Abuse-Deterrent|\d+(\.\d+)?\s*(ML|HR|ACTUAT|MG|hr)\b)\s*", re.IGNORECASE
)
_STRENGTH = re.compile(r"\s\d[\d.,]*\s*(MG|MCG|G|UNT|ML|MEQ|%|ACTUAT)\b.*$", re.IGNORECASE)
_BRAND = re.compile(r"\[[^\]]*\]")
_SALT = re.compile(
    r"\s(hydrochloride|hydrobromide|sodium|potassium|calcium|sulfate|succinate|maleate|tartrate"
    r"|bitartrate|acetate|phosphate|mesylate|besylate|fumarate|citrate|monohydrate|propionate)$"
)
_PLAIN_NAME = re.compile(r"[a-z][a-z' -]{3,60}")
_PRODUCT_WORDS = re.compile(r"\b(pack|system|kit|patch|device|day)\b")


class GenericName(NamedTuple):
    ingredients: list[str] | None
    source: str


def generic_name(code: str, description: str | None) -> GenericName:
    if known := drug_ingredients().get(code):
        return GenericName(known, "drugs.csv")
    if parsed := read_description(description or ""):
        return GenericName(parsed, "description")
    return GenericName(None, "unmapped")


def read_description(description: str) -> list[str] | None:
    """'24 HR Metformin hydrochloride 500 MG Tablet' gives ['metformin'].

    Returns None for brand packs and anything without a strength: a brand name such as
    'Yaz 28 Day Pack' must never be published as if it were a generic name.
    """
    names = []
    for part in re.split(r"\s+/\s+", _BRAND.sub("", description)):
        name = part.strip()
        while (shorter := _LEADING.sub("", name)) != name:
            name = shorter
        if not _STRENGTH.search(name):
            return None
        name = _STRENGTH.sub("", name).strip().lower()
        while (shorter := _SALT.sub("", name)) != name:
            name = shorter
        if not _PLAIN_NAME.fullmatch(name) or _PRODUCT_WORDS.search(name):
            return None
        names.append(name)
    return sorted(set(names))
