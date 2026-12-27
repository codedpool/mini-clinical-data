"""Answers the research question a second time, without using the pipeline.

Written straight from the brief with Python's standard library only: no DuckDB, no shared SQL, no
rule files. If the two agree on exactly which patients count, a mistake would have to have been
made twice in two different ways.
"""

import csv
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

DIABETES = "44054006"
HBA1C = "4548-4"
THRESHOLD = 5.7
ADULT = 18

csv.field_size_limit(10_000_000)


@dataclass(frozen=True)
class IndependentAnswer:
    patients: frozenset[str]  # raw IDs, never printed
    rows_read: dict[str, int]


def answer(data_dir: Path, as_of: date) -> IndependentAnswer:
    rows_read: dict[str, int] = {}

    def rows(name: str) -> Iterator[dict[str, str]]:
        """Yield usable rows, counting every row including unusable ones."""
        rows_read[name] = 0
        with (data_dir / f"{name}.csv").open(
            encoding="utf-8-sig", errors="replace", newline=""
        ) as file:
            reader = csv.reader(file)
            header = [column.strip().upper() for column in next(reader)]
            for values in reader:
                if not values:
                    continue
                rows_read[name] += 1
                if len(values) == len(header):
                    yield {k: v.strip() for k, v in zip(header, values, strict=True)}

    births: dict[str, date] = {}
    conflicting = set()
    for row in rows("patients"):
        born = _day(row["BIRTHDATE"], as_of)
        if row["ID"] in births and births[row["ID"]] != born:
            conflicting.add(row["ID"])
        if row["ID"] and born:
            births[row["ID"]] = born
    for patient in conflicting:
        del births[patient]

    def known_day(patient: str, text: str) -> date | None:
        day = _day(text, as_of)
        return day if day and patient in births and day >= births[patient] else None

    diabetic = {
        row["PATIENT"]
        for row in rows("conditions")
        if row["CODE"] == DIABETES and known_day(row["PATIENT"], row["START"])
    }

    # A row is metformin if it says so, or if its code says so on another row.
    metformin_codes = set()
    first_by_code: dict[tuple[str, str], date] = {}
    for row in rows("medications"):
        patient, code = row["PATIENT"], row["CODE"]
        if "metformin" in row["DESCRIPTION"].lower():
            metformin_codes.add(code)
        if code and (day := known_day(patient, row["START"])):
            first_by_code[patient, code] = min(day, first_by_code.get((patient, code), day))
    first_metformin: dict[str, date] = {}
    for (patient, code), day in first_by_code.items():
        if code in metformin_codes:
            first_metformin[patient] = min(day, first_metformin.get(patient, day))

    adults = {p for p, day in first_metformin.items() if _age(births[p], day) >= ADULT}

    high_later = set()
    for row in rows("observations"):
        if row["CODE"] != HBA1C or row["PATIENT"] not in first_metformin:
            continue
        day, percent = known_day(row["PATIENT"], row["DATE"]), _percent(row["VALUE"], row["UNITS"])
        if day and percent and day > first_metformin[row["PATIENT"]] and percent > THRESHOLD:
            high_later.add(row["PATIENT"])

    return IndependentAnswer(frozenset(adults & diabetic & high_later), rows_read)


def _day(text: str, as_of: date) -> date | None:
    if not re.match(r"\d{4}-\d{2}-\d{2}($|[T ])", text):
        return None
    try:
        day = date.fromisoformat(text[:10])
    except ValueError:
        return None
    return day if date(1900, 1, 1) <= day <= as_of else None


def _age(born: date, day: date) -> int:
    had_birthday = (day.month, day.day) >= (born.month, born.day)
    return day.year - born.year - (0 if had_birthday else 1)


def _percent(value: str, unit: str) -> float | None:
    if not re.fullmatch(r"[+-]?[0-9]+(\.[0-9]+)?(e[+-]?[0-9]+)?", value.lower()):
        return None
    number = float(value)
    unit = unit.lower()
    if unit == "mmol/mol" and 15 <= number <= 200:
        return round(0.09148 * number + 2.152, 4)
    return number if unit in ("%", "percent") and 2 <= number <= 20 else None
