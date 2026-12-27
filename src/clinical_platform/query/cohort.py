"""Finds which patients match a study. Internal only: callers must go through the guard."""

from dataclasses import dataclass

import duckdb

from clinical_platform.errors import StudyError
from clinical_platform.query.spec import (
    Condition,
    Criterion,
    Drug,
    Lab,
    Person,
    StartEvent,
    Study,
)

Cohort = frozenset[str]
Sql = tuple[str, list[object]]

# Strictly a later or earlier calendar day for `after` and `before`.
_TIMING = {
    "any_time": "true",
    "before": "e.day < s.day",
    "on_or_before": "e.day <= s.day",
    "same_day": "e.day = s.day",
    "on_or_after": "e.day >= s.day",
    "after": "e.day > s.day",
}


@dataclass(frozen=True)
class Step:
    label: str
    cohort: Cohort


def everyone(con: duckdb.DuckDBPyConnection) -> Cohort:
    return _ids(con, ("SELECT patient_id FROM patient", []))


def find_steps(con: duckdb.DuckDBPyConnection, study: Study) -> list[Step]:
    """Apply the study one condition at a time. The last step is the final cohort."""
    steps: list[Step] = []
    current = everyone(con)

    def narrow(label: str, matching: Cohort, *, exclude: bool = False) -> None:
        nonlocal current
        current = current - matching if exclude else current & matching
        steps.append(Step(label, current))

    _load_start(con, study)
    if study.start_event:
        narrow(_start_label(study.start_event), _started(con))
    for criterion in study.all_of:
        narrow(_label(criterion), _matching(con, criterion))
    if study.any_of:
        options = [_matching(con, criterion) for criterion in study.any_of]
        narrow(" or ".join(map(_label, study.any_of)), frozenset().union(*options))
    for criterion in study.none_of:
        narrow(f"Not: {_label(criterion)}", _matching(con, criterion), exclude=True)
    if study.age_at_start:
        low, high = study.age_at_start.min, study.age_at_start.max
        query = """SELECT patient_id FROM start_event
                   WHERE age_years >= coalesce(?, 0) AND age_years <= coalesce(?, 90)"""
        limits = (
            f"{low} or over" if low is not None else "",
            f"up to {high}" if high is not None else "",
        )
        label = f"Aged {' and '.join(filter(None, limits))} at start"
        narrow(label, _ids(con, (query, [low, high])))
    return steps


def _load_start(con: duckdb.DuckDBPyConnection, study: Study) -> None:
    if study.start_event is None or study.start_event.event is None:
        con.execute(
            "CREATE OR REPLACE TEMP TABLE start_event (patient_id VARCHAR, day DATE, age_years INT)"
        )
        return
    events, values = _events(con, study.start_event.event)
    order = "ASC" if study.start_event.pick == "first" else "DESC"
    con.execute(
        f"""CREATE OR REPLACE TEMP TABLE start_event AS SELECT patient_id, day, age_years
            FROM ({events})
            QUALIFY row_number() OVER (PARTITION BY patient_id ORDER BY day {order}) = 1""",  # noqa: S608
        values,
    )


def _started(con: duckdb.DuckDBPyConnection) -> Cohort:
    return _ids(con, ("SELECT patient_id FROM start_event", []))


def _matching(con: duckdb.DuckDBPyConnection, criterion: Criterion) -> Cohort:
    if criterion.person:
        return _ids(con, _person(criterion.person))
    assert criterion.event is not None  # noqa: S101 - guaranteed by Criterion's validator
    events, values = _events(con, criterion.event)
    timing = _TIMING[criterion.when]
    if criterion.within_days:
        timing += " AND abs(e.day - s.day) <= ?"
        values = [*values, criterion.within_days]
    join = "" if criterion.when == "any_time" else "JOIN start_event s USING (patient_id)"
    query = f"SELECT e.patient_id, e.day, e.number, e.words FROM ({events}) e {join} WHERE {timing}"  # noqa: S608
    if criterion.lab:
        query, values = _judge(criterion.lab, query, values)
    return _ids(con, (f"SELECT DISTINCT patient_id FROM ({query})", values))  # noqa: S608


def _events(con: duckdb.DuckDBPyConnection, event: Condition | Drug | Lab) -> Sql:
    """Every matching event with one shared shape: patient, day, age and, for labs, a result."""
    if isinstance(event, Condition):
        return (
            """SELECT patient_id, start_date AS day, age_years, NULL AS number, NULL AS words
               FROM condition WHERE list_contains(?::VARCHAR[], code)""",
            [event.codes],
        )
    if isinstance(event, Drug):
        return (
            """SELECT patient_id, start_date AS day, age_years, NULL AS number, NULL AS words
               FROM medication WHERE list_contains(ingredients, ?)""",
            [event.ingredient.strip().lower()],
        )
    _check_unit(con, event)
    return (
        """SELECT patient_id, result_date AS day, age_years, value_number AS number,
                  value_text AS words FROM observation WHERE code = ?""",
        [event.code],
    )


def _judge(lab: Lab, events: str, values: list[object]) -> Sql:
    """Choose the results to look at first, then apply the limits to those."""
    if lab.pick != "any":
        order = "ASC" if lab.pick == "first" else "DESC"
        events = f"""SELECT * FROM ({events})
            QUALIFY rank() OVER (PARTITION BY patient_id ORDER BY day {order}) = 1"""  # noqa: S608
    tests: list[tuple[str, object]] = [
        ("number > ?", lab.above),
        ("number >= ?", lab.at_least),
        ("number < ?", lab.below),
        ("number <= ?", lab.at_most),
        ("words = ?", lab.text),
    ]
    used = [(test, value) for test, value in tests if value is not None]
    where = " AND ".join(test for test, _ in used) or "true"
    return f"SELECT * FROM ({events}) WHERE {where}", [*values, *(v for _, v in used)]  # noqa: S608


def _check_unit(con: duckdb.DuckDBPyConnection, lab: Lab) -> None:
    """Refuse a limit written in another unit, rather than quietly comparing unlike numbers."""
    if lab.unit is None:
        return
    query = "SELECT any_value(unit) FROM observation WHERE code = ?"
    row = con.execute(query, [lab.code]).fetchone()
    if row and row[0] and row[0] != lab.unit:
        raise StudyError(f"Test {lab.code} is stored in {row[0]}. Write the limits in that unit.")


def _person(person: Person) -> Sql:
    return (
        """SELECT patient_id FROM patient WHERE sex = coalesce(?, sex)
           AND race = coalesce(?, race) AND ethnicity = coalesce(?, ethnicity)""",
        [person.sex, person.race, person.ethnicity],
    )


def _ids(con: duckdb.DuckDBPyConnection, sql: Sql) -> Cohort:
    return frozenset(patient_id for (patient_id,) in con.execute(*sql).fetchall())


def _start_label(start: StartEvent) -> str:
    return f"{'Started' if start.drug else 'Had'} {describe(start)}"


def _label(criterion: Criterion) -> str:
    if criterion.label:
        return criterion.label
    words = describe(criterion)
    if criterion.when != "any_time":
        words += f", {criterion.when.replace('_', ' ')} start"
    if criterion.within_days:
        words += f" (within {criterion.within_days} days)"
    return words


def describe(item: StartEvent | Criterion) -> str:
    if item.condition:
        return f"diagnosis {', '.join(item.condition.codes)}"
    if item.drug:
        return item.drug.ingredient.lower()
    if lab := item.lab:
        limits = {"above": lab.above, "at least": lab.at_least, "below": lab.below}
        limits |= {"at most": lab.at_most}
        words = [f"{name} {value:g}" for name, value in limits.items() if value is not None]
        return " ".join([f"lab {lab.code}", " and ".join(words)]).strip()
    person = item.person if isinstance(item, Criterion) else None
    return ", ".join(person.model_dump(exclude_none=True).values()) if person else ""
