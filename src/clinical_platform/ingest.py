"""Reads the four CSV files into a private staging database, as text, keeping line numbers."""

import csv
from pathlib import Path

import duckdb

from clinical_platform.errors import LayoutError
from clinical_platform.progress import Progress

REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "patients": (
        "Id", "BIRTHDATE", "DEATHDATE", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN",
        "RACE", "ETHNICITY", "GENDER", "ADDRESS",
    ),
    "conditions": ("START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"),
    "medications": (
        "START", "STOP", "PATIENT", "PAYER", "ENCOUNTER", "CODE", "DESCRIPTION", "DISPENSES",
        "REASONCODE", "REASONDESCRIPTION",
    ),
    "observations": (
        "DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE",
    ),
}  # fmt: skip


def check_layout(data_dir: Path) -> dict[str, list[str]]:
    """Return each file's header, or explain exactly what is missing."""
    if not data_dir.is_dir():
        raise LayoutError(f"Data folder not found: {data_dir}")
    problems: list[str] = []
    headers: dict[str, list[str]] = {}
    for name, required in REQUIRED_COLUMNS.items():
        path = data_dir / f"{name}.csv"
        if not path.is_file():
            problems.append(f"{path.name} is missing")
            continue
        header = _read_header(path)
        found = {column.upper() for column in header}
        if not header:
            problems.append(f"{path.name} is empty")
        elif len(found) != len(header):
            problems.append(f"{path.name} has two columns with the same name")
        elif missing := [column for column in required if column.upper() not in found]:
            problems.append(f"{path.name} has no column {', '.join(missing)}")
        headers[name] = header
    if problems:
        raise LayoutError("Cannot use this data folder: " + "; ".join(problems) + ".")
    return headers


def load(
    con: duckdb.DuckDBPyConnection, data_dir: Path, progress: Progress | None = None
) -> dict[str, int]:
    """Load every file and return how many data rows each one holds, malformed rows included."""
    headers = check_layout(data_dir)
    con.execute("CREATE TABLE malformed (file VARCHAR, line BIGINT)")
    rows_read = {}
    for name, header in headers.items():
        rows_read[name] = _load_file(con, name, data_dir, header)
        if progress:
            progress.finished("read", {name: rows_read[name]})
    return rows_read


def _read_header(path: Path) -> list[str]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as file:
        return [column.strip() for column in next(csv.reader(file), [])]


def _load_file(con: duckdb.DuckDBPyConnection, name: str, data_dir: Path, header: list[str]) -> int:
    # Columns are read by position under neutral names, so no text from a file becomes SQL.
    position = {column.upper(): i for i, column in enumerate(header)}
    all_columns = ", ".join(f"'c{i}': 'VARCHAR'" for i in range(len(header)))
    wanted = ", ".join(
        f"nullif(trim(c{position[column.upper()]}), '') AS \"{column}\""
        for column in REQUIRED_COLUMNS[name]
    )
    # Exact repeats must match on every column, including ones we do not otherwise use.
    unused = [
        i for c, i in position.items() if c not in {r.upper() for r in REQUIRED_COLUMNS[name]}
    ]
    others = ", ".join(f"c{i}" for i in unused) or "NULL"
    con.execute(
        f"""
        CREATE TEMP TABLE loaded AS
        SELECT row_number() OVER () AS seq, {wanted}, hash({others}) AS other_columns
        FROM read_csv(?, auto_detect = false, header = true, delim = ',', quote = '"',
            escape = '"', columns = {{{all_columns}}}, store_rejects = true,
            rejects_table = 'bad_{name}', rejects_scan = 'scan_{name}')
        """,  # noqa: S608 - only fixed names and column positions are inserted
        [str(data_dir / f"{name}.csv")],
    )
    # DuckDB numbers only the good rows, so add back the bad ones that came before each.
    con.execute(
        f"""
        CREATE TEMP TABLE bad AS
        SELECT line, row_number() OVER (ORDER BY line) AS nth FROM
            (SELECT DISTINCT line FROM bad_{name});
        CREATE TABLE raw_{name} AS
        SELECT seq + 1 + coalesce(nth, 0) AS line, loaded.* EXCLUDE (seq)
        FROM loaded ASOF LEFT JOIN (SELECT line - 1 - nth AS good_before, nth FROM bad) b
            ON loaded.seq > b.good_before;
        INSERT INTO malformed SELECT '{name}', line FROM bad;
        """  # noqa: S608 - `name` is one of our four fixed file names
    )
    row = con.execute(f"SELECT (SELECT count(*) FROM raw_{name}) + count(*) FROM bad").fetchone()  # noqa: S608
    con.execute("DROP TABLE loaded; DROP TABLE bad")
    assert row is not None  # noqa: S101 - count(*) always returns a row
    return int(row[0])
