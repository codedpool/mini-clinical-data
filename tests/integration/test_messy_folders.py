"""Random mess in every file. The run must finish, lose nothing and agree with the second answer."""

import csv
import random
from pathlib import Path

import pytest

from clinical_platform.checks import independent, leaks
from clinical_platform.pipeline import RunOptions, run
from clinical_platform.privacy import Pseudonymizer, load_key
from clinical_platform.query.service import QueryService
from clinical_platform.query.spec import Study
from clinical_platform.sample import HBA1C, HEADERS, Sample
from conftest import AS_OF, run_sample

DATE_COLUMNS = {"START", "STOP", "DATE", "BIRTHDATE", "DEATHDATE"}
DATES = ["", "2020-02-30", "2035-01-01", "1890-01-01", "03/04/2019", " 2010-06-01 ", "null"]
VALUES = ["", "5.7", "5.71", " 9.1 ", "high", "NaN", "inf", "75", "48", "-3", "9,1", ">7"]
UNITS = ["", "%", "Percent", "MMOL/MOL", "null", "mg/dL"]
TEXTS = ["", "null", "not available", "O'Brien {}", 'a "quoted" {}', "two\nlines {}", "é 🙂 {}"]


def make_a_mess(data: Path, seed: int) -> None:
    pick = random.Random(seed)  # noqa: S311 - invented data, not security
    for name in HEADERS:
        path = data / f"{name}.csv"
        with path.open(encoding="utf-8", newline="") as file:
            header, *rows = csv.reader(file)
        ids = [row[header.index("PATIENT" if "PATIENT" in header else "Id")] for row in rows]
        for number in range(12):
            row, place = pick.choice(rows), pick.randrange(len(header))
            column = header[place]
            choices = {"VALUE": VALUES, "UNITS": UNITS, "PATIENT": [*ids, "", "nobody"]}
            choices |= dict.fromkeys(DATE_COLUMNS, DATES)
            row[place] = pick.choice(choices.get(column, TEXTS)).format(f"{seed}{number}000{place}")
        rows += [list(pick.choice(rows)), ["only one"]]
        order = pick.sample(range(len(header)), len(header))
        mixed = [[row[i] for i in order] if len(row) == len(order) else row for row in rows]
        with path.open("w", encoding=pick.choice(["utf-8", "utf-8-sig"]), newline="") as file:
            writer = csv.writer(file, lineterminator=pick.choice(["\n", "\r\n"]))
            writer.writerow([pick.choice([str.lower, str.upper])(header[i]) for i in order])
            writer.writerows(mixed)


@pytest.mark.parametrize("seed", range(4))
def test_random_mess_is_survived(seed: int, tmp_path: Path, study: Study) -> None:
    sample = Sample(seed)
    sample.add_people(40)
    data = sample.save(tmp_path / "data")
    make_a_mess(data, seed)
    options = RunOptions(data, tmp_path / "out", tmp_path / "private", AS_OF)
    report = run(options)
    second = independent.answer(data, AS_OF)
    assert {file.file: file.read for file in report.files} == second.rows_read
    service = QueryService(options.out_dir, options.private_dir)
    ours = service.matching_patients(study)
    service.close()
    made_up = Pseudonymizer(load_key(options.private_dir)).made_up_id
    assert ours == {made_up("patient", raw) for raw in second.patients}


def test_a_blank_type_does_not_lose_the_row(tmp_path: Path) -> None:
    sample = Sample()
    patient = sample.patient(AS_OF.replace(year=1970))
    unlisted = {"CODE": "99999-9", "DESCRIPTION": "Something new"}
    sample.result(patient, "2020-01-01", 7, unlisted, UNITS="mg/dL")
    sample.result(patient, "2020-01-02", "clear", unlisted)
    report = run_sample(sample, tmp_path).report
    assert [file.kept for file in report.files if file.file == "observations"] == [2]


def test_leak_scan_reads_any_header_case_and_any_script(tmp_path: Path) -> None:
    sample = Sample()
    patient = sample.patient(AS_OF.replace(year=1970), FIRST="राम", LAST="कुमार")
    sample.result(patient, "2020-01-01", 7, HBA1C)
    data = sample.save(tmp_path / "data")
    for path in data.iterdir():
        header, rest = path.read_text(encoding="utf-8").split("\n", 1)
        path.write_text(f"{header.lower()}\n{rest}", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "notes.txt").write_text(f"seen: {patient}\nराम कुमार came in", encoding="utf-8")
    assert leaks.scan(data, out) == ["notes.txt contains a raw ID", "notes.txt contains a raw name"]


def test_words_typed_into_an_id_column_do_not_block_publishing(tmp_path: Path) -> None:
    sample = Sample()
    patient = sample.patient(AS_OF.replace(year=1970), SSN="not available")
    note = {"CODE": "5778-6", "DESCRIPTION": "Color of Urine", "TYPE": "text"}
    for _ in range(12):
        sample.result(sample.patient(AS_OF.replace(year=1970)), "2020-01-01", "not available", note)
    sample.result(patient, "2020-01-01", "not available", note)
    assert run_sample(sample, tmp_path).report.unexplained_rows() == []
