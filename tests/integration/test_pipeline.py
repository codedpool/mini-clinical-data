import csv
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pytest

from clinical_platform.checks import independent, leaks
from clinical_platform.errors import PlatformError
from clinical_platform.pipeline import RunOptions, run
from clinical_platform.privacy import Pseudonymizer, load_key
from clinical_platform.query.service import QueryService
from clinical_platform.query.spec import Study
from clinical_platform.sample import DIABETES, GLOBULIN, HBA1C, METFORMIN, Sample
from conftest import AS_OF, Finished, run_sample

PUBLISHED_COLUMNS = {
    "patient": "patient_id name_id address_id ssn_id drivers_id passport_id sex race ethnicity "
    "birth_date death_date is_90_plus",
    "condition": "patient_id encounter_id start_date stop_date code name age_years after_death",
    "medication": "patient_id encounter_id payer_id start_date stop_date code product_name "
    "generic_name ingredients dispenses reason_code reason_name near_repeat age_years after_death",
    "observation": "patient_id encounter_id result_date code name value_number unit value_text "
    "age_years after_death",
    "release": "dataset_id as_of",
}


def research(finished: Finished) -> duckdb.DuckDBPyConnection:
    path = finished.options.out_dir / "research" / "research.duckdb"
    return duckdb.connect(str(path), read_only=True)


def cohort(finished: Finished, study: Study) -> frozenset[str]:
    service = QueryService(finished.options.out_dir, finished.options.private_dir)
    try:
        return service.matching_patients(study)
    finally:
        service.close()


def rules_hit(finished: Finished) -> dict[str, int]:
    return {rule.name: rule.rows for rule in finished.report.rules if rule.rows}


def test_agrees_with_the_independent_calculation(finished: Finished, study: Study) -> None:
    second = independent.answer(finished.options.data_dir, AS_OF)
    maker = Pseudonymizer(load_key(finished.options.private_dir))
    ours = cohort(finished, study)
    assert ours == {maker.made_up_id("patient", raw) for raw in second.patients}
    assert ours
    assert second.rows_read == {f.file: f.read for f in finished.report.files}


def test_only_approved_columns_are_published(finished: Finished) -> None:
    with research(finished) as con:
        tables = [name for (name,) in con.execute("SHOW TABLES").fetchall()]
        found = {t: {row[0] for row in con.execute(f"DESCRIBE {t}").fetchall()} for t in tables}
    assert found == {table: set(columns.split()) for table, columns in PUBLISHED_COLUMNS.items()}


def test_planted_private_values_never_reach_any_file(finished: Finished) -> None:
    assert leaks.scan(finished.options.data_dir, finished.options.out_dir) == []
    for path in finished.options.out_dir.rglob("*"):
        if path.is_file():
            content = path.read_bytes().lower()
            assert b"secretfirst" not in content
            assert b"hidden street" not in content


def test_leak_scan_really_finds_leaks(finished: Finished, tmp_path: Path) -> None:
    with (finished.options.data_dir / "patients.csv").open(encoding="utf-8", newline="") as file:
        victim = next(csv.DictReader(file))
    (tmp_path / "note.txt").write_text(f"about {victim['FIRST'].upper()}, ssn {victim['SSN']}")
    with duckdb.connect(str(tmp_path / "x.duckdb")) as con:
        con.execute("CREATE TABLE t AS SELECT ? AS who", [victim["Id"]])
    findings = leaks.scan(finished.options.data_dir, tmp_path)
    assert findings == [
        "note.txt contains a raw SSN",
        "note.txt contains a raw name",
        "x.duckdb:t.who contains a raw ID",
    ]


def test_all_dates_of_a_patient_move_together(tmp_path: Path) -> None:
    born, started, tested = date(1960, 2, 29), date(2010, 1, 1), date(2011, 6, 15)
    sample = Sample()
    person = sample.treated_diabetic(born, started)
    sample.result(person, tested, 6.5, HBA1C)
    done = run_sample(sample, tmp_path)
    with research(done) as con:
        row = con.execute(
            """SELECT birth_date, c.start_date, m.start_date, result_date
               FROM patient JOIN condition c USING (patient_id)
               JOIN medication m USING (patient_id) JOIN observation USING (patient_id)"""
        ).fetchone()
    assert row is not None
    moves = {new - old for new, old in zip(row, (born, started, started, tested), strict=True)}
    assert len(moves) == 1
    assert moves != {timedelta(0)}


def test_answer_survives_new_keys_and_unshifted_dates(tmp_path: Path, study: Study) -> None:
    sizes, ids = set(), []
    for name, shift in (("a", True), ("b", True), ("c", False)):
        sample = Sample(seed=5)
        sample.add_people(48)
        done = run_sample(sample, tmp_path / name, shift_dates=shift)
        found = cohort(done, study)
        sizes.add(len(found))
        ids.append(found)
    assert len(sizes) == 1
    assert ids[0].isdisjoint(ids[1])


def test_same_key_gives_the_same_research_data(tmp_path: Path) -> None:
    sample = Sample(seed=6)
    sample.add_people(20)
    contents = []
    for _ in range(2):
        done = run_sample(sample, tmp_path)
        with research(done) as con:
            contents.append([con.execute(f"FROM {t}").fetchall() for t in PUBLISHED_COLUMNS])
    assert contents[0] == contents[1]


def test_swapped_protein_labels_are_corrected(tmp_path: Path) -> None:
    protein = GLOBULIN | {"CODE": "2885-2", "DESCRIPTION": "Protein", "UNITS": "g/dL"}
    sample = Sample()
    person = sample.patient(date(1960, 1, 1))
    sample.result(person, "2010-01-01", 2.7, GLOBULIN)
    sample.result(person, "2010-01-02", 27, GLOBULIN)
    sample.result(person, "2010-01-03", 68.6, protein)
    sample.result(person, "2010-01-04", 6.9, protein)
    with research(run_sample(sample, tmp_path)) as con:
        rows = con.execute(
            "SELECT value_number, unit FROM observation ORDER BY result_date"
        ).fetchall()
    assert rows == [(2.7, "g/dL"), (2.7, "g/dL"), (6.86, "g/dL"), (6.9, "g/dL")]


def test_messy_but_valid_csv_is_read_correctly(tmp_path: Path) -> None:
    """BOM, reordered and extra columns, quoted commas and a broken row in the middle."""
    sample = Sample()
    people = [sample.patient(date(1960, 1, 1)) for _ in range(3)]
    data = sample.save(tmp_path / "source")
    lines = ["DESCRIPTION,CODE,EXTRA,PATIENT,STOP,START,ENCOUNTER"]
    lines.append(f'"Fracture, ankle",1,x,{people[0]},,2010-01-01,e1')
    lines.append("broken,row")
    lines.append(f"Cough,2,x,{people[1]},,2010-02-30,e2")
    lines.append(f"Cough,2,x,{people[2]},,2010-01-03,e3")
    (data / "conditions.csv").write_text("\n".join(lines), encoding="utf-8-sig")
    options = RunOptions(data, tmp_path / "out", tmp_path / "private", AS_OF)
    report = run(options)
    counts = {f.file: f for f in report.files}["conditions"]
    assert (counts.read, counts.kept, counts.rejected) == (4, 2, 2)
    with (options.out_dir / "steward/row_log.csv").open(encoding="utf-8", newline="") as file:
        rows = [r for r in csv.DictReader(file) if r["file"] == "conditions"]
    logged = [(r["line"], r["rule"]) for r in rows]
    assert logged == [("3", "malformed_row"), ("4", "impossible_date")]
    with duckdb.connect(str(options.out_dir / "research/research.duckdb"), read_only=True) as con:
        assert ("Fracture, ankle",) in con.execute("SELECT name FROM condition").fetchall()


def test_conflicting_patients_and_unlisted_labs(tmp_path: Path) -> None:
    sample = Sample()
    twice = sample.patient(date(1960, 1, 1))
    sample.patient(date(1961, 1, 1), Id=twice)
    person = sample.patient(date(1960, 1, 1), DEATHDATE="1950-01-01")
    new_test = {"CODE": "NEW-1", "DESCRIPTION": "New test", "TYPE": "numeric"}
    for day, unit in ((1, "mg"), (2, "mg"), (3, "stone")):
        sample.result(person, f"2010-01-0{day}", 5, new_test, UNITS=unit)
    sample.result(person, "2010-01-04", "", HBA1C)
    sample.result(person, "2093-01-04", 6, HBA1C)
    sample.prescription(person, "2010-01-01", METFORMIN, STOP="soon")
    sample.add("conditions", {"PATIENT": person, **DIABETES})
    assert rules_hit(run_sample(sample, tmp_path)) == {
        "conflicting_patient_rows": 2,
        "death_date_unusable": 1,
        "unlisted_lab_test": 2,
        "unit_not_convertible": 1,
        "blank_result": 1,
        "date_out_of_range": 1,
        "stop_date_unreadable": 1,
        "missing_key_field": 1,
        "rare_race_grouped": 1,
    }


def test_folder_without_any_patients_still_finishes(tmp_path: Path, study: Study) -> None:
    assert cohort(run_sample(Sample(), tmp_path), study) == frozenset()


def test_never_overwrites_a_folder_it_did_not_make(tmp_path: Path) -> None:
    precious = tmp_path / "out" / "thesis.txt"
    precious.parent.mkdir()
    precious.write_text("mine")
    with pytest.raises(PlatformError):
        run_sample(Sample(), tmp_path)
    assert precious.read_text() == "mine"
