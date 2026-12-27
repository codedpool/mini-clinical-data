"""Holds the open research data for the server, and can swap it for a newer run."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from clinical_platform.pipeline import MIN_GROUP
from clinical_platform.query.service import Answer, QueryService
from clinical_platform.query.spec import Study


class Step(BaseModel):
    label: str
    patients: int | None


class CountReply(BaseModel):
    """`patients` is null when the count is refused. The reason is deliberately not included."""

    title: str
    released: bool
    patients: int | None
    message: str
    funnel: list[Step]


class Desk:
    def __init__(self, out_dir: Path, private_dir: Path, official: Study) -> None:
        self.out_dir = out_dir
        self.official = official
        self._private_dir = private_dir
        self._lock = threading.RLock()
        self._open()

    def count(self, study: Study) -> CountReply:
        with self._lock:
            return _reply(self._service.count(study))

    def report(self, name: str) -> Any:
        """One of the data owner's reports, or None if it has not been made yet."""
        path = self.out_dir / "steward" / f"{name}.json"
        with self._lock:
            return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def quality(self) -> Any:
        """The quality report as everyone may see it. The data owner's file keeps every number."""
        report = self.report("quality_report")
        for rule in report["rules"] if report else []:
            rule["rows"] = shareable(rule["rows"])
            del rule["rows_by_file"]
        return report

    @contextmanager
    def let_go(self) -> Iterator[None]:
        """Close the data while it is replaced. Questions asked meanwhile simply wait."""
        with self._lock:
            self._service.close()
            try:
                yield
            finally:
                self._open()

    def _open(self) -> None:
        self._service = QueryService(self.out_dir, self._private_dir)
        # Answered before anyone can ask anything else, so no later question can block it.
        self.official_answer = _reply(self._service.count(self.official))
        self.catalog = self._service.catalog()


def shareable(rows: int) -> int | None:
    """Hide 1 to 9, because some rules count the very patients who share a rare trait."""
    return None if 0 < rows < MIN_GROUP else rows


def _reply(answer: Answer) -> CountReply:
    return CountReply(
        title=answer.title,
        released=answer.patients is not None,
        patients=answer.patients,
        message=answer.message,
        funnel=[Step(label=step.label, patients=step.patients) for step in answer.funnel],
    )
