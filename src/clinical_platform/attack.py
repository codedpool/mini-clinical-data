"""Breaks the pipeline on purpose and reports how it responds.

Bad rows of every kind go into one invented data folder, the real pipeline runs on it, and each
case checks what happened to its own row or patient.
"""

import csv
import json
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import duckdb

from clinical_platform.errors import LayoutError, LeakError, PlatformError, StudyError
from clinical_platform.pipeline import RunOptions, run
from clinical_platform.privacy import Pseudonymizer, load_key
from clinical_platform.query.service import QueryService
from clinical_platform.query.spec import Study, load_study
from clinical_platform.sample import DIABETES, HBA1C, LISINOPRIL, METFORMIN, Sample

AS_OF = date(2026, 1, 1)
BORN = date(1970, 5, 17)
STARTED = date(2015, 3, 10)
LATER = date(2015, 9, 1)

REFUSED_FOR: dict[type[PlatformError], str] = {
    StudyError: "not a valid study",
    LayoutError: "files or columns missing",
    LeakError: "a private value would have got out",
}


@dataclass(frozen=True)
class CaseResult:
    group: str
    attack: str
    expected: str
    actual: str

    @property
    def passed(self) -> bool:
        return self.expected == self.actual

    def as_dict(self) -> dict[str, str | bool]:
        return asdict(self) | {"passed": self.passed}


@dataclass(frozen=True)
class _Outcome:
    """Everything a case may look at after the run."""

    log: dict[tuple[str, int], set[str]]
    cohort: frozenset[str]
    made_up: Callable[[str], str]
    con: duckdb.DuckDBPyConnection

    def rule(self, file: str, line: int) -> str:
        return ", ".join(sorted(self.log.get((file, line), {"accepted"})))

    def counted(self, patient: str) -> str:
        return "counted" if self.made_up(patient) in self.cohort else "not counted"


_Check = Callable[[_Outcome], str]
_Case = tuple[str, str, _Check]


def save_report(results: list[CaseResult], out_dir: Path) -> None:
    """Keep the results next to the quality report, for the results page."""
    text = json.dumps([result.as_dict() for result in results], indent=2)
    (out_dir / "steward" / "attack_report.json").write_text(text, encoding="utf-8")


def run_attacks(study_path: Path) -> Iterator[CaseResult]:
    """Yield each result as soon as it is known."""
    study = load_study(study_path)
    with tempfile.TemporaryDirectory(prefix="clinical-attack-") as folder:
        work = Path(folder)
        yield from _bad_rows(work / "rows", study)
        yield from _bad_queries(work / "rows", study)
        yield from _bad_study_files(work)
        yield from _bad_folders(work / "folders")


def _bad_rows(work: Path, study: Study) -> list[CaseResult]:
    sample = Sample(seed=7)
    sample.add_people(60)
    cases = [*_value_cases(sample), *_record_cases(sample), *_boundary_cases(sample)]
    data = sample.save(work / "data")
    run(RunOptions(data, work / "out", work / "private", AS_OF))

    log: dict[tuple[str, int], set[str]] = {}
    with (work / "out/steward/row_log.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            log.setdefault((row["file"], int(row["line"])), set()).add(
                f"{row['action']}: {row['rule']}"
            )
    pseudonymizer = Pseudonymizer(load_key(work / "private"))
    service = QueryService(work / "out", work / "private")
    try:
        cohort = service.matching_patients(study)
    finally:
        service.close()
    with duckdb.connect(str(work / "out/research/research.duckdb"), read_only=True) as con:
        outcome = _Outcome(log, cohort, lambda raw: pseudonymizer.made_up_id("patient", raw), con)
        return [CaseResult("Bad rows", a, expected, check(outcome)) for a, expected, check in cases]


def _value_cases(sample: Sample) -> list[_Case]:
    converted = sample.treated_diabetic(BORN, STARTED)
    in_mmol = sample.result(converted, LATER, 75, HBA1C, UNITS="mmol/mol")
    wrong_label = sample.treated_diabetic(BORN, STARTED)
    as_percent = sample.result(wrong_label, LATER, 48, HBA1C)
    no_unit = sample.result(wrong_label, LATER, 7.7, HBA1C, UNITS="")
    not_number = sample.result(wrong_label, LATER, "high", HBA1C)
    note = "Seen by Secretfirst123456 Secretlast123456"
    what = {"CODE": "75325-1", "DESCRIPTION": "Symptom", "TYPE": "text"}
    named = sample.result(wrong_label, LATER, note, what)
    return [
        (
            "HbA1c of 75 sent in mmol/mol instead of %",
            "changed: unit_converted, counted",
            lambda o: f"{o.rule('observations', in_mmol)}, {o.counted(converted)}",
        ),
        (
            "HbA1c of 48 labelled % (really mmol/mol)",
            "rejected: value_implausible, not counted",
            lambda o: f"{o.rule('observations', as_percent)}, {o.counted(wrong_label)}",
        ),
        ("HbA1c with no unit", "rejected: missing_unit", lambda o: o.rule("observations", no_unit)),
        (
            "HbA1c of 'high' instead of a number",
            "rejected: value_not_numeric",
            lambda o: o.rule("observations", not_number),
        ),
        (
            "Patient name typed into a text result",
            "changed: rare_text_masked",
            lambda o: o.rule("observations", named),
        ),
    ]


def _record_cases(sample: Sample) -> list[_Case]:
    person = sample.patient(BORN)
    no_such_day = sample.diagnosis(person, "2019-02-30", DIABETES)
    before_birth = sample.result(person, "1950-01-01", 6.5, HBA1C)
    backwards = sample.prescription(person, LATER, LISINOPRIL, STOP="2015-01-01T00:00:00Z")
    visit = {"START": LATER, "PATIENT": person, "ENCOUNTER": sample.new_id(), **DIABETES}
    sample.add("conditions", visit)
    repeated = sample.add("conditions", visit)
    broken = sample.add_text("conditions", "2015-01-01,only,three\n")

    unborn = sample.patient(date(2093, 1, 1))
    unborn_row = sample.diagnosis(unborn, LATER, DIABETES)
    stranger = sample.new_id()
    unknown = sample.prescription(stranger, STARTED, METFORMIN)

    twins = [sample.patient(BORN, SSN="999-11-2222") for _ in range(2)]

    def separate(outcome: _Outcome) -> str:
        ids = [outcome.made_up(raw) for raw in twins]
        query = "SELECT count(DISTINCT ssn_id) FROM patient WHERE list_contains(?, patient_id)"
        row = outcome.con.execute(query, [ids]).fetchone()
        return "kept as 2 unlinked patients" if row == (2,) else "merged or linked"

    def absent(outcome: _Outcome) -> str:
        query = "SELECT count(*) FROM medication WHERE patient_id = ?"
        row = outcome.con.execute(query, [outcome.made_up(stranger)]).fetchone()
        found = "absent from research data" if row == (0,) else "in the research data"
        return f"{outcome.rule('medications', unknown)}, {found}"

    return [
        (
            "Diagnosis on 30 February",
            "rejected: impossible_date",
            lambda o: o.rule("conditions", no_such_day),
        ),
        (
            "Lab result before birth",
            "rejected: before_birth",
            lambda o: o.rule("observations", before_birth),
        ),
        (
            "Diagnosis for a patient born in 2093",
            "rejected: patient_was_rejected",
            lambda o: o.rule("conditions", unborn_row),
        ),
        (
            "Prescription for an unknown patient",
            "rejected: unknown_patient, absent from research data",
            absent,
        ),
        (
            "Prescription that stops before it starts",
            "changed: stop_before_start",
            lambda o: o.rule("medications", backwards),
        ),
        (
            "The same diagnosis twice",
            "duplicate_removed: exact_duplicate",
            lambda o: o.rule("conditions", repeated),
        ),
        (
            "Row with missing columns",
            "rejected: malformed_row",
            lambda o: o.rule("conditions", broken),
        ),
        ("Two patients sharing one SSN", "kept as 2 unlinked patients", separate),
    ]


def _boundary_cases(sample: Sample) -> list[_Case]:
    same_day = sample.treated_diabetic(BORN, STARTED)
    sample.result(same_day, STARTED, 9.0, HBA1C)
    exactly = sample.treated_diabetic(BORN, STARTED)
    sample.result(exactly, LATER, 5.7, HBA1C)
    birthday = sample.treated_diabetic(date(1997, 3, 10), STARTED)
    sample.result(birthday, LATER, 9.0, HBA1C)
    day_short = sample.treated_diabetic(date(1997, 3, 11), STARTED)
    sample.result(day_short, LATER, 9.0, HBA1C)
    return [
        (
            "High HbA1c later on the same day metformin started",
            "not counted",
            lambda o: o.counted(same_day),
        ),
        ("HbA1c of exactly 5.7%", "not counted", lambda o: o.counted(exactly)),
        (
            "Metformin started on the 18th birthday",
            "counted",
            lambda o: o.counted(birthday),
        ),
        (
            "Metformin started the day before the 18th birthday",
            "not counted",
            lambda o: o.counted(day_short),
        ),
    ]


def _bad_queries(work: Path, study: Study) -> list[CaseResult]:
    service = QueryService(work / "out", work / "private")

    def ask(question: dict[str, object]) -> str:
        reply = service.count(Study.model_validate(question))
        return f"refused: {reply.reason}" if reply.patients is None else "answered"

    try:
        official = "answered" if service.count(study).patients is not None else "refused"
        nudged = study.model_dump(exclude_none=True)
        limits = nudged["all_of"][1]["lab"]
        limits["at_least"] = limits.pop("above")
        aimed: dict[str, object] = {
            "title": "One person",
            "start_event": {"drug": {"ingredient": "metformin"}},
            "age_at_start": {"min": 17, "max": 17},
        }
        nobody: dict[str, object] = {
            "title": "Nobody",
            "all_of": [{"condition": {"codes": ["0000"]}}],
        }
        few_out: dict[str, object] = {
            "title": "Nearly everyone",
            "none_of": _only_exactly_threshold(),
        }
        return [
            CaseResult("Bad queries", "The research question itself", "answered", official),
            CaseResult(
                "Bad queries",
                "Same question with 'above 5.7' changed to '5.7 or above', to subtract the two",
                "refused: differs from an earlier released count by fewer than 10 patients",
                ask(nudged),
            ),
            CaseResult(
                "Bad queries",
                "Query built to single out one patient",
                "refused: fewer than 10 patients match",
                ask(aimed),
            ),
            CaseResult(
                "Bad queries",
                "Query that matches nobody (a zero also tells you something)",
                "refused: fewer than 10 patients match",
                ask(nobody),
            ),
            CaseResult(
                "Bad queries",
                "Query for everyone except a handful",
                "refused: fewer than 10 patients are left out",
                ask(few_out),
            ),
        ]
    finally:
        service.close()


def _only_exactly_threshold() -> list[dict[str, object]]:
    """Only the handful of patients with a result of exactly 5.7."""
    return [{"lab": {"code": "4548-4", "at_least": 5.7, "at_most": 5.7}}]


def _bad_study_files(work: Path) -> list[CaseResult]:
    texts = {
        "SQL typed into a study's diagnosis code": (
            'title: x\nall_of: [{condition: {codes: ["1\'; DROP TABLE patient; --"]}}]'
        ),
        "Study asking for a list of patient IDs": (
            "title: x\nshow: patient_id\nall_of: [{condition: {codes: ['44054006']}}]"
        ),
    }
    results = []
    for number, (attack, text) in enumerate(texts.items()):
        path = work / f"study{number}.yaml"
        path.write_text(text, encoding="utf-8")
        actual = _refusal(lambda path=path: load_study(path))  # type: ignore[misc]
        results.append(
            CaseResult("Bad queries", attack, f"refused: {REFUSED_FOR[StudyError]}", actual)
        )
    return results


def _bad_folders(work: Path) -> Iterator[CaseResult]:
    def missing_file(data: Path) -> None:
        (data / "medications.csv").unlink()

    def empty_file(data: Path) -> None:
        (data / "conditions.csv").write_text("", encoding="utf-8")

    def missing_column(data: Path) -> None:
        path = data / "observations.csv"
        path.write_text(path.read_text("utf-8").replace("VALUE", "RESULT", 1), "utf-8")

    def name_in_description(data: Path) -> None:
        names = (data / "patients.csv").read_text("utf-8").splitlines()[1].split(",")
        path = data / "conditions.csv"
        path.write_text(path.read_text("utf-8").replace("Diabetes", names[7], 1), "utf-8")

    attacks: list[tuple[str, Callable[[Path], None], type[PlatformError]]] = [
        ("Folder without medications.csv", missing_file, LayoutError),
        ("Empty conditions.csv", empty_file, LayoutError),
        ("observations.csv without its VALUE column", missing_column, LayoutError),
        ("Patient name hidden in a diagnosis name", name_in_description, LeakError),
    ]
    for number, (attack, damage, error) in enumerate(attacks):
        sample = Sample(seed=number)
        # One diagnosis per name, so the planted name becomes the published wording.
        person = sample.patient(BORN)
        sample.diagnosis(person, STARTED, DIABETES)
        folder = work / str(number)
        data = sample.save(folder / "data")
        damage(data)
        options = RunOptions(data, folder / "out", folder / "private", AS_OF)
        actual = _refusal(lambda options=options: run(options))  # type: ignore[misc]
        left = "nothing published" if not (folder / "out").exists() else "output left behind"
        expected = f"refused: {REFUSED_FOR[error]}, nothing published"
        yield CaseResult("Bad folders", attack, expected, f"{actual}, {left}")


def _refusal(action: Callable[[], object]) -> str:
    try:
        action()
    except PlatformError as error:
        return f"refused: {REFUSED_FOR.get(type(error), type(error).__name__)}"
    return "accepted"
