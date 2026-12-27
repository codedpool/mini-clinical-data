"""The only door to the research data. Everything that leaves has been through the guard."""

import threading
from dataclasses import dataclass
from pathlib import Path

import duckdb

from clinical_platform.errors import PlatformError
from clinical_platform.query import cohort as cohorts
from clinical_platform.query.guard import MIN_COUNT, Guard, Reason
from clinical_platform.query.spec import Study

REFUSAL = "Not released: this count could point to a small group of people."


@dataclass(frozen=True)
class FunnelStep:
    label: str
    patients: int | None


@dataclass(frozen=True)
class Answer:
    title: str
    patients: int | None
    funnel: list[FunnelStep]
    reason: Reason | None  # for the steward; never sent to researchers

    @property
    def message(self) -> str:
        return REFUSAL if self.patients is None else f"{self.patients} patients"


class QueryService:
    def __init__(self, out_dir: Path, private_dir: Path) -> None:
        store = out_dir / "research" / "research.duckdb"
        if not store.is_file():
            raise PlatformError(f"No research data in {out_dir}. Run `clinical run` first.")
        self._con = duckdb.connect(str(store), read_only=True)
        self._lock = threading.Lock()
        row = self._con.execute("SELECT dataset_id FROM release").fetchone()
        self._guard = Guard(private_dir / "ledger.sqlite", row[0] if row else "")
        self._everyone = cohorts.everyone(self._con)

    def close(self) -> None:
        self._con.close()

    def count(self, study: Study) -> Answer:
        with self._lock:
            steps = cohorts.find_steps(self._con, study)
        final = steps[-1].cohort
        # The answer goes first, so its own funnel can never be the reason it is refused.
        if reason := self._guard.review(final, self._everyone):
            return Answer(study.title, None, [], reason)
        funnel = [FunnelStep(step.label, self._release(step.cohort)) for step in steps]
        return Answer(study.title, len(final), funnel, None)

    def _release(self, cohort: cohorts.Cohort) -> int | None:
        """A funnel step is a count like any other, so it follows the same rules."""
        return None if self._guard.review(cohort, self._everyone) else len(cohort)

    def matching_patients(self, study: Study) -> cohorts.Cohort:
        """The cohort itself, for verification by the data steward. Never exposed by the API."""
        with self._lock:
            return cohorts.find_steps(self._con, study)[-1].cohort

    def catalog(self) -> dict[str, list[dict[str, str | None]]]:
        """What can be asked about. Leaves out anything fewer than 10 patients have."""
        queries = {
            "conditions": """SELECT code, any_value(name) AS name, NULL AS unit
                FROM condition GROUP BY code
                HAVING count(DISTINCT patient_id) >= ? ORDER BY name""",
            "drugs": """SELECT ingredient AS code, ingredient AS name, NULL AS unit
                FROM (SELECT patient_id, unnest(ingredients) AS ingredient FROM medication)
                GROUP BY ingredient HAVING count(DISTINCT patient_id) >= ? ORDER BY name""",
            "labs": """SELECT code, min(name) AS name, any_value(unit) AS unit
                FROM observation GROUP BY code
                HAVING count(DISTINCT patient_id) >= ? ORDER BY name""",
        }
        with self._lock:
            return {
                kind: [
                    {"code": code, "name": name, "unit": unit}
                    for code, name, unit in self._con.execute(query, [MIN_COUNT]).fetchall()
                ]
                for kind, query in queries.items()
            }
