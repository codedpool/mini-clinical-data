"""Searches every output for identifying values taken from the raw files.

Values are split into words, and an output fails if it contains the same words in the same order,
whatever the punctuation or capitals. So `123-45-6789`, `123 45 6789` and a name inside a sentence
are all caught.

ID columns are searched only for values with a digit in them, because people also type things like
"not available" there.

Limit: an ordinary single word such as the surname "Long" is only searched for together with the
first name. Alone it would match harmless text like "long acting".
"""

import csv
import re
from collections.abc import Iterable, Iterator
from pathlib import Path

import duckdb

from clinical_platform.ingest import read_header

Words = tuple[str, ...]

_WORD = re.compile(r"[^\W_]+")  # letters and digits of any script
_MIN_DIGITS_ALONE = 8
_ID_COLUMNS = ("ID", "SSN", "DRIVERS", "PASSPORT", "ADDRESS")
_EVENT_ID_COLUMNS = {
    "conditions": ("PATIENT", "ENCOUNTER"),
    "medications": ("PATIENT", "ENCOUNTER", "PAYER"),
    "observations": ("PATIENT", "ENCOUNTER"),
}


def scan(data_dir: Path, out_dir: Path) -> list[str]:
    """Return one line per leak, naming the place and the kind of value but never the value."""
    private = _private_values(data_dir)
    longest = max((len(words) for words in private), default=0)
    findings = set()
    for place, text in _output_texts(out_dir):
        words = tuple(_WORD.findall(text.lower()))
        for start in range(len(words)):
            for end in range(start + 1, min(start + longest, len(words)) + 1):
                if kind := private.get(words[start:end]):
                    findings.add(f"{place} contains a raw {kind}")
    return sorted(findings)


def _private_values(data_dir: Path) -> dict[Words, str]:
    private: dict[Words, str] = {}

    def add(kind: str, value: str | None) -> None:
        words = tuple(_WORD.findall((value or "").lower()))
        if len(words) > 1 or (words and _distinctive(words[0])):
            private.setdefault(words, kind)

    def add_id(kind: str, value: str | None) -> None:
        if any(character.isdigit() for character in value or ""):
            add(kind, value)

    path = data_dir / "patients.csv"
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as file:
        reader = csv.DictReader(file)
        reader.fieldnames = [name.strip().upper() for name in reader.fieldnames or []]
        for row in reader:
            for column in _ID_COLUMNS:
                add_id(column, row[column])
            first, last, maiden = (row[c] or "" for c in ("FIRST", "LAST", "MAIDEN"))
            for surname in filter(None, (last, maiden)):
                add("name", surname)
                if first:
                    add("name", first)
                    add("name", f"{first} {surname}")
                    add("name", f"{surname} {first}")

    with duckdb.connect() as con:
        for name, columns in _EVENT_ID_COLUMNS.items():
            path = data_dir / f"{name}.csv"
            header = [column.upper() for column in read_header(path)]
            names = ", ".join(f"'c{i}'" for i in range(len(header)))
            for column in columns:
                query = f"""SELECT DISTINCT c{header.index(column)} FROM read_csv(?,
                    names = [{names}], all_varchar = true, header = true, delim = ',',
                    quote = '"', escape = '"', ignore_errors = true)"""  # noqa: S608
                for (value,) in con.execute(query, [str(path)]).fetchall():
                    add_id(column, value)
    return private


def _distinctive(word: str) -> bool:
    """Could this single word only be an identifier? Plain words and short numbers could not."""
    if word.isdigit():
        return len(word) >= _MIN_DIGITS_ALONE
    return len(word) > 3 and any(character.isdigit() for character in word)


def _output_texts(out_dir: Path) -> Iterator[tuple[str, str]]:
    for path in sorted(p for p in out_dir.rglob("*") if p.is_file()):
        if path.suffix == ".duckdb":
            with duckdb.connect(str(path), read_only=True) as con:
                for (table,) in con.execute("SHOW TABLES").fetchall():
                    yield from _distinct_texts(con, f'"{table}"', f"{path.name}:{table}")
        elif path.suffix in {".parquet", ".csv"}:
            source = "'" + str(path).replace("'", "''") + "'"
            with duckdb.connect() as con:
                yield from _distinct_texts(con, source, path.name)
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            yield from ((path.name, line) for line in text.splitlines())


def _distinct_texts(
    con: duckdb.DuckDBPyConnection, source: str, place: str
) -> Iterable[tuple[str, str]]:
    for column, kind, *_ in con.execute(f"DESCRIBE SELECT * FROM {source}").fetchall():  # noqa: S608
        yield place, column
        if "VARCHAR" not in kind:
            continue
        query = f'SELECT DISTINCT "{column}"::VARCHAR FROM {source} WHERE "{column}" IS NOT NULL'  # noqa: S608
        for (value,) in con.execute(query).fetchall():
            yield f"{place}.{column}", value
