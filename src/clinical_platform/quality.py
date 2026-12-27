"""Counts what each rule did and proves that no row disappeared without a reason."""

from dataclasses import asdict, dataclass
from typing import Any

import duckdb

from clinical_platform.errors import PlatformError
from clinical_platform.rules import quality_rules

RESEARCH_TABLE = {
    "patients": "patient",
    "conditions": "condition",
    "medications": "medication",
    "observations": "observation",
}
REMOVING_ACTIONS = ("rejected", "duplicate_removed", "withheld")
MIN_GROUP = 10


def shareable(rows: int) -> int | None:
    """Hide 1 to 9, because some rules count the very patients who share a rare trait."""
    return None if 0 < rows < MIN_GROUP else rows


@dataclass(frozen=True)
class RuleCount:
    name: str
    action: str
    why: str
    rows_by_file: dict[str, int]

    @property
    def rows(self) -> int:
        return sum(self.rows_by_file.values())


@dataclass(frozen=True)
class FileCount:
    file: str
    read: int
    kept: int
    rejected: int
    duplicate_removed: int
    withheld: int

    @property
    def unexplained(self) -> int:
        return self.read - self.kept - self.rejected - self.duplicate_removed - self.withheld


@dataclass(frozen=True)
class QualityReport:
    dataset_id: str
    files: list[FileCount]
    rules: list[RuleCount]

    def unexplained_rows(self) -> list[str]:
        return [count.file for count in self.files if count.unexplained != 0]

    def as_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "files": [asdict(f) | {"unexplained": f.unexplained} for f in self.files],
            "rules": [asdict(r) | {"rows": r.rows} for r in self.rules],
        }


def build_report(
    con: duckdb.DuckDBPyConnection, dataset_id: str, rows_read: dict[str, int]
) -> QualityReport:
    counts: dict[str, dict[str, int]] = {name: {} for name in quality_rules()}
    query = "SELECT rule, file, count(*) FROM issue GROUP BY ALL ORDER BY ALL"
    for rule, file, rows in con.execute(query).fetchall():
        if rule not in counts:
            raise PlatformError(f"The SQL used an undocumented rule: {rule}")
        counts[rule][file] = rows
    rules = [RuleCount(n, r.action, r.why, counts[n]) for n, r in quality_rules().items()]

    files = []
    for file, read in rows_read.items():
        kept = con.execute(f"SELECT count(*) FROM research.{RESEARCH_TABLE[file]}").fetchone()  # noqa: S608
        removed = {
            action: sum(r.rows_by_file.get(file, 0) for r in rules if r.action == action)
            for action in REMOVING_ACTIONS
        }
        files.append(FileCount(file, read, kept[0] if kept else 0, **removed))
    return QualityReport(dataset_id, files, rules)
