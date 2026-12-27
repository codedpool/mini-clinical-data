"""Loads and checks the rule files in this folder."""

import csv
from functools import cache
from importlib.resources import files
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

Action = Literal["rejected", "duplicate_removed", "withheld", "repaired", "flagged"]
Range = tuple[float, float]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class QualityRule(_Strict):
    action: Action
    why: str


class Conversion(_Strict):
    factor: float
    offset: float = 0
    input: Range = (float("-inf"), float("inf"))


class Mislabel(_Strict):
    label: str
    values: Range
    actual: str


class LabTest(_Strict):
    unit: str
    plausible: Range = (float("-inf"), float("inf"))
    convert: dict[str, Conversion] = Field(default_factory=dict)
    mislabelled: list[Mislabel] = Field(default_factory=list)


class LabRules(_Strict):
    unit_spellings: dict[str, str]
    names_kept_as_written: list[str]
    tests: dict[str, LabTest]

    def spellings(self) -> dict[str, str]:
        """Lower-case spelling to standard spelling, for every unit the rules mention."""
        known = {test.unit for test in self.tests.values()}
        known |= {unit for test in self.tests.values() for unit in test.convert}
        return {unit.lower(): unit for unit in sorted(known)} | self.unit_spellings


def _read(name: str) -> str:
    return (files(__package__) / name).read_text(encoding="utf-8")


@cache
def quality_rules() -> dict[str, QualityRule]:
    return {k: QualityRule(**v) for k, v in yaml.safe_load(_read("quality_rules.yaml")).items()}


@cache
def lab_rules() -> LabRules:
    return LabRules.model_validate(yaml.safe_load(_read("labs.yaml")))


@cache
def drug_ingredients() -> dict[str, list[str]]:
    rows = csv.DictReader(_read("drugs.csv").splitlines())
    return {row["code"]: row["ingredients"].split("|") for row in rows}


def fingerprint_source() -> str:
    """All rule text, so a rule change counts as a new release of the dataset."""
    return "".join(_read(n) for n in ("quality_rules.yaml", "labs.yaml", "drugs.csv"))
