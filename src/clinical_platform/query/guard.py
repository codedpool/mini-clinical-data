"""Decides whether a count may be released.

Two rules look at one count: refuse small groups, and refuse when only a few people are left out.

The third looks across counts. "HbA1c above 5.7" and "5.7 or above" can both be large, yet
subtracting them reveals how many patients sit in between. So every released cohort is remembered,
and a new one is refused if it differs from any earlier one by only 1 to 9 patients.
"""

import sqlite3
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from pathlib import Path

from clinical_platform.query.cohort import Cohort

MIN_COUNT = 10


class Reason(StrEnum):
    """Why a count was refused. For the data steward only: researchers see one fixed message."""

    SMALL_GROUP = "fewer than 10 patients match"
    FEW_LEFT_OUT = "fewer than 10 patients are left out"
    TOO_CLOSE = "differs from an earlier released count by fewer than 10 patients"


class Guard:
    """One shared ledger per dataset, so two people cannot combine their answers either."""

    def __init__(self, ledger: Path, dataset_id: str) -> None:
        self._path = ledger
        self._dataset_id = dataset_id
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with self._ledger() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS released
                   (dataset_id TEXT, cohort BLOB, UNIQUE (dataset_id, cohort))"""
            )

    def review(self, cohort: Cohort, everyone: Cohort) -> Reason | None:
        """Return why the count must be refused, or None after recording it as released."""
        if len(cohort) < MIN_COUNT:
            return Reason.SMALL_GROUP
        if 0 < len(everyone - cohort) < MIN_COUNT:
            return Reason.FEW_LEFT_OUT
        # Checking and recording share one write lock, so simultaneous queries cannot slip past.
        with self._ledger() as db:
            query = "SELECT cohort FROM released WHERE dataset_id = ?"
            for (blob,) in db.execute(query, [self._dataset_id]):
                if 0 < len(cohort ^ _unpack(blob)) < MIN_COUNT:
                    return Reason.TOO_CLOSE
            db.execute(
                "INSERT OR IGNORE INTO released VALUES (?, ?)", [self._dataset_id, _pack(cohort)]
            )
        return None

    @contextmanager
    def _ledger(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.execute("COMMIT")
        finally:
            db.close()


def _pack(cohort: Cohort) -> bytes:
    return zlib.compress("\n".join(sorted(cohort)).encode())


def _unpack(blob: bytes) -> Cohort:
    return frozenset(zlib.decompress(blob).decode().split("\n"))
