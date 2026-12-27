"""Runs the whole pipeline: raw CSV folder in, private research dataset out."""

import csv
import hashlib
import json
import shutil
import tempfile
from collections.abc import Iterable, Sequence
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import date
from importlib.resources import files
from pathlib import Path

import duckdb
import pyarrow as pa

from clinical_platform import ingest
from clinical_platform.checks import leaks
from clinical_platform.drugs import generic_name
from clinical_platform.errors import LeakError, PlatformError, ReconciliationError
from clinical_platform.privacy import Pseudonymizer, load_key
from clinical_platform.progress import Listener, Progress
from clinical_platform.quality import QualityReport, build_report
from clinical_platform.rules import fingerprint_source, lab_rules

EARLIEST_DATE = date(1900, 1, 1)
MIN_GROUP = 10
MAX_TEXT_LENGTH = 200
RESEARCH_TABLES = ("patient", "condition", "medication", "observation")
TRANSFORMATIONS = (
    "01_common.sql",
    "02_patients.sql",
    "03_shared_event_rules.sql",
    "04_conditions_and_medications.sql",
    "05_observations.sql",
)


@dataclass(frozen=True)
class RunOptions:
    data_dir: Path
    out_dir: Path
    private_dir: Path
    as_of: date
    shift_dates: bool = True


def run(
    options: RunOptions,
    listener: Listener | None = None,
    while_swapping: AbstractContextManager[None] | None = None,
) -> QualityReport:
    """Build everything in a side folder and swap it in only if every check passes.

    `while_swapping` surrounds the moment the old results are replaced, so that a running server
    can let go of them.
    """
    progress = Progress(listener)
    ingest.check_layout(options.data_dir)
    _refuse_foreign_folder(options.out_dir)
    key = load_key(options.private_dir, options.out_dir)
    pseudonymizer = Pseudonymizer(key, shift_dates=options.shift_dates)

    options.out_dir.parent.mkdir(parents=True, exist_ok=True)
    building = Path(tempfile.mkdtemp(prefix=".building-", dir=options.out_dir.parent))
    try:
        with tempfile.TemporaryDirectory(prefix="clinical-staging-") as staging:
            report = _build(
                options, pseudonymizer, Path(staging) / "staging.duckdb", building, progress
            )
        findings = leaks.scan(options.data_dir, building)
        if findings:
            raise LeakError("Leak scan failed, nothing was published: " + "; ".join(findings))
        progress.finished("scan", {"files": sum(p.is_file() for p in building.rglob("*"))})
        with while_swapping or nullcontext():
            _swap_in(building, options.out_dir)
    finally:
        shutil.rmtree(building, ignore_errors=True)
    return report


def _swap_in(building: Path, out_dir: Path) -> None:
    """Replace the old results in one step, putting them back if that fails."""
    previous = building.with_name(building.name + "-previous")
    try:
        if out_dir.exists():
            out_dir.rename(previous)
        building.rename(out_dir)
    except OSError:
        if previous.exists() and not out_dir.exists():
            previous.rename(out_dir)
        raise PlatformError(f"Could not replace {out_dir}. Is `clinical serve` using it?") from None
    shutil.rmtree(previous, ignore_errors=True)


def _refuse_foreign_folder(out_dir: Path) -> None:
    """Never overwrite a folder this pipeline did not create."""
    if not out_dir.exists():
        return
    ours = (out_dir / "steward" / "quality_report.json").is_file()
    if not out_dir.is_dir() or (any(out_dir.iterdir()) and not ours):
        raise PlatformError(f"{out_dir} exists and was not made by this pipeline. Choose another.")


def _build(
    options: RunOptions,
    pseudonymizer: Pseudonymizer,
    staging: Path,
    building: Path,
    progress: Progress,
) -> QualityReport:
    research_dir, steward_dir = building / "research", building / "steward"
    research_dir.mkdir()
    steward_dir.mkdir()
    dataset_id = pseudonymizer.fingerprint(_content_hash(options))

    con = duckdb.connect(str(staging))
    step = "loading the files"
    try:
        rows_read = ingest.load(con, options.data_dir, progress)
        _load_rules(con, options.as_of)
        for script in TRANSFORMATIONS:
            step = script
            con.execute(_sql(script))
            progress.finished("clean", _rows_per_rule(con))
        step = "making up IDs"
        _load_made_up_ids(con, pseudonymizer)
        # A separate file: a dropped table can leave readable raw bytes in a database.
        con.execute(f"ATTACH '{_quoted(research_dir / 'research.duckdb')}' AS research")
        step = "06_publish.sql"
        con.execute(_sql("06_publish.sql"))
        con.execute(
            "CREATE TABLE research.release AS SELECT ?::VARCHAR AS dataset_id, ?::DATE AS as_of",
            [dataset_id, options.as_of],
        )
        step = "writing the reports"
        report = build_report(con, dataset_id, rows_read)
        _write_outputs(con, report, research_dir, steward_dir)
        progress.finished("private", {file.file: file.kept for file in report.files})
    except duckdb.Error as error:
        # Database messages can quote data, so only the kind of error is shown.
        kind = type(error).__name__
        raise PlatformError(f"The pipeline stopped at '{step}' ({kind}).") from None
    finally:
        con.close()
    if gaps := report.unexplained_rows():
        raise ReconciliationError(f"Rows are unaccounted for in: {', '.join(gaps)}.")
    return report


def _rows_per_rule(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    return dict(con.execute("SELECT rule, count(*) FROM issue GROUP BY rule").fetchall())


def _content_hash(options: RunOptions) -> str:
    """Identifies the files and rules. The run date is left out on purpose: running again tomorrow
    must not hand anyone an empty ledger."""
    total = hashlib.sha256(fingerprint_source().encode())
    for name in ingest.REQUIRED_COLUMNS:
        with (options.data_dir / f"{name}.csv").open("rb") as file:
            total.update(hashlib.file_digest(file, "sha256").digest())
    return total.hexdigest()


def _sql(name: str) -> str:
    return (files("clinical_platform") / "sql" / name).read_text(encoding="utf-8")


def _quoted(path: Path) -> str:
    return str(path).replace("'", "''")


def _load_rules(con: duckdb.DuckDBPyConnection, as_of: date) -> None:
    labs = lab_rules()
    _table(
        con,
        "config (as_of DATE, earliest_date DATE, min_group INTEGER, max_text_length INTEGER)",
        [(as_of, EARLIEST_DATE, MIN_GROUP, MAX_TEXT_LENGTH)],
    )
    _table(con, "unit_spelling (spelling VARCHAR, unit VARCHAR)", labs.spellings().items())
    _table(con, "shared_code (code VARCHAR)", [(code,) for code in labs.names_kept_as_written])
    _table(
        con,
        "lab_test (code VARCHAR, unit VARCHAR, low DOUBLE, high DOUBLE)",
        [(code, test.unit, *test.plausible) for code, test in labs.tests.items()],
    )
    _table(
        con,
        "unit_conversion (code VARCHAR, from_unit VARCHAR, factor DOUBLE, shift DOUBLE, "
        "low DOUBLE, high DOUBLE)",
        [
            (code, unit, rule.factor, rule.offset, *rule.input)
            for code, test in labs.tests.items()
            for unit, rule in test.convert.items()
        ],
    )
    _table(
        con,
        "unit_mislabelled (code VARCHAR, label VARCHAR, low DOUBLE, high DOUBLE, actual VARCHAR)",
        [
            (code, rule.label, *rule.values, rule.actual)
            for code, test in labs.tests.items()
            for rule in test.mislabelled
        ],
    )
    drugs = con.execute(
        "SELECT DISTINCT CODE, DESCRIPTION FROM raw_medications WHERE CODE IS NOT NULL"
    ).fetchall()
    _table(
        con,
        "drug_generic (code VARCHAR, description VARCHAR, ingredients VARCHAR[], source VARCHAR)",
        [(code, text, *generic_name(code, text)) for code, text in drugs],
    )


def _table(
    con: duckdb.DuckDBPyConnection, definition: str, rows: Iterable[Sequence[object]]
) -> None:
    con.execute(f"CREATE TABLE {definition}")
    if rows := list(rows):
        name, marks = definition.split(" ", 1)[0], ", ".join("?" for _ in rows[0])
        con.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)  # noqa: S608


def _load_made_up_ids(con: duckdb.DuckDBPyConnection, pseudonymizer: Pseudonymizer) -> None:
    patients = _column(con, "SELECT raw_id FROM clean_patient")
    # Every made-up ID depends on the patient, not on the hidden value, so two patients who
    # share an address or an SSN cannot be linked through it.
    columns: dict[str, list[str] | list[int]] = {"raw_id": patients}
    for kind in ("patient", "name", "address", "ssn", "drivers", "passport"):
        columns[f"{kind}_id"] = _made_up(pseudonymizer, kind, patients)
    columns["shift_days"] = [pseudonymizer.shift_days(raw) for raw in patients]
    _copy_in(con, "patient_key", columns)

    encounters = _column(
        con,
        """SELECT raw_encounter FROM clean_condition
           UNION SELECT raw_encounter FROM clean_medication
           UNION SELECT raw_encounter FROM clean_observation""",
    )
    payers = _column(con, "SELECT DISTINCT raw_payer FROM clean_medication")
    for kind, raw in (("encounter", encounters), ("payer", payers)):
        _copy_in(con, f"{kind}_key", {"raw": raw, "made_up": _made_up(pseudonymizer, kind, raw)})


def _column(con: duckdb.DuckDBPyConnection, query: str) -> list[str]:
    return [value for (value,) in con.execute(query).fetchall() if value is not None]


def _made_up(pseudonymizer: Pseudonymizer, kind: str, raw: list[str]) -> list[str]:
    result = [pseudonymizer.made_up_id(kind, value) for value in raw]
    if len(set(result)) != len(raw):
        raise PlatformError(f"Two {kind} IDs collided. Use a different key.")
    return result


def _copy_in(
    con: duckdb.DuckDBPyConnection, name: str, columns: dict[str, list[str] | list[int]]
) -> None:
    arrow = pa.table(
        {
            name: pa.array(values, pa.int32() if name == "shift_days" else pa.string())
            for name, values in columns.items()
        }
    )
    con.register("incoming", arrow)
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM incoming")  # noqa: S608 - fixed names
    con.unregister("incoming")


def _write_outputs(
    con: duckdb.DuckDBPyConnection, report: QualityReport, research_dir: Path, steward_dir: Path
) -> None:
    for table in RESEARCH_TABLES:
        target = _quoted(research_dir / f"{table}.parquet")
        con.execute(f"COPY research.{table} TO '{target}' (FORMAT parquet, COMPRESSION zstd)")
    actions = {rule.name: rule.action for rule in report.rules}
    log = con.execute(
        "SELECT file, line, rule, field FROM issue ORDER BY file, line, rule"
    ).fetchall()
    with (steward_dir / "row_log.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("file", "line", "action", "rule", "field"))
        writer.writerows((f, line, actions[rule], rule, field) for f, line, rule, field in log)
    (steward_dir / "quality_report.json").write_text(
        json.dumps(report.as_dict(), indent=2), encoding="utf-8"
    )
