"""The shape of a study: what a researcher may ask for, and nothing else.

A study is a short YAML or JSON document. Unknown fields are refused, and there is no way to pass
SQL, so the worst a bad study can do is fail validation.
"""

from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from clinical_platform.errors import StudyError

Code = Annotated[str, Field(pattern=r"^[A-Za-z0-9.\-]{1,30}$")]
Words = Annotated[str, Field(min_length=1, max_length=120)]
When = Literal["any_time", "before", "on_or_before", "same_day", "on_or_after", "after"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Condition(_Strict):
    codes: Annotated[list[Code], Field(min_length=1, max_length=50)]


class Drug(_Strict):
    """One generic ingredient. Combination products containing it count too."""

    ingredient: Words


class Lab(_Strict):
    """A result inside the given limits. `pick` decides which result per patient is judged."""

    code: Code
    unit: Words | None = None
    above: float | None = None
    at_least: float | None = None
    below: float | None = None
    at_most: float | None = None
    text: Words | None = None
    pick: Literal["any", "first", "last"] = "any"


class Person(_Strict):
    sex: Literal["F", "M"] | None = None
    race: Literal["white", "black", "asian", "native", "other"] | None = None
    ethnicity: Literal["hispanic", "nonhispanic"] | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.model_dump(exclude_none=True):
            raise ValueError("person needs at least one of sex, race or ethnicity")
        return self


class _Event(_Strict):
    condition: Condition | None = None
    drug: Drug | None = None
    lab: Lab | None = None

    @property
    def event(self) -> Condition | Drug | Lab | None:
        return self.condition or self.drug or self.lab

    def _count(self) -> int:
        return sum(x is not None for x in (self.condition, self.drug, self.lab))


class StartEvent(_Event):
    """The event a study is timed from, such as the first metformin prescription."""

    pick: Literal["first", "last"] = "first"

    @model_validator(mode="after")
    def _one_event(self) -> Self:
        if self._count() != 1:
            raise ValueError("start_event needs exactly one of condition, drug or lab")
        return self


class Criterion(_Event):
    person: Person | None = None
    label: Words | None = None
    when: When = "any_time"
    within_days: Annotated[int, Field(ge=1, le=36500)] | None = None

    @model_validator(mode="after")
    def _one_kind(self) -> Self:
        if self._count() + (self.person is not None) != 1:
            raise ValueError("each criterion needs exactly one of condition, drug, lab or person")
        if self.person and (self.when != "any_time" or self.within_days):
            raise ValueError("person criteria have no timing")
        if self.within_days and self.when in ("any_time", "same_day"):
            raise ValueError("within_days needs when: before, on_or_before, on_or_after or after")
        return self


class AgeRange(_Strict):
    """Whole years. Ages of 90 and over are all stored as 90."""

    min: Annotated[int, Field(ge=0, le=90)] | None = None
    max: Annotated[int, Field(ge=0, le=89)] | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if self.min is None and self.max is None:
            raise ValueError("age_at_start needs min, max or both")
        return self


class Study(_Strict):
    title: Words
    start_event: StartEvent | None = None
    age_at_start: AgeRange | None = None
    all_of: Annotated[list[Criterion], Field(max_length=20)] = Field(default_factory=list)
    any_of: Annotated[list[Criterion], Field(max_length=20)] = Field(default_factory=list)
    none_of: Annotated[list[Criterion], Field(max_length=20)] = Field(default_factory=list)

    @model_validator(mode="after")
    def _timing_needs_a_start(self) -> Self:
        criteria = [*self.all_of, *self.any_of, *self.none_of]
        if self.start_event is None:
            if self.age_at_start:
                raise ValueError("age_at_start needs a start_event")
            if any(c.when != "any_time" for c in criteria):
                raise ValueError("when needs a start_event")
            if not criteria:
                raise ValueError("a study needs a start_event or at least one criterion")
        return self


def load_study(path: Path) -> Study:
    try:
        return Study.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise StudyError(f"Study file not found: {path}") from None
    except yaml.YAMLError:
        raise StudyError(f"{path.name} is not valid YAML.") from None
    except ValidationError as error:
        raise StudyError(f"{path.name} is not a valid study: {explain(error)}") from None


def explain(error: ValidationError) -> str:
    """Where and why a study is wrong, without repeating what was typed."""
    parts = []
    for detail in error.errors(include_input=False, include_url=False):
        place = ".".join(str(step) for step in detail["loc"])
        parts.append(f"{place}: {detail['msg']}" if place else detail["msg"])
    return "; ".join(parts)
