"""One finished run on invented patients, shared by the tests that only read from it."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pytest

from clinical_platform.cli import OFFICIAL_STUDY
from clinical_platform.pipeline import RunOptions, run
from clinical_platform.quality import QualityReport
from clinical_platform.query.spec import Study, load_study
from clinical_platform.sample import Sample

AS_OF = date(2026, 1, 1)


@dataclass(frozen=True)
class Finished:
    options: RunOptions
    report: QualityReport


def run_sample(sample: Sample, folder: Path, **changes: object) -> Finished:
    data = sample.save(folder / "data")
    settings: dict[str, object] = {"private_dir": folder / "private", "as_of": AS_OF} | changes
    options = RunOptions(data, folder / "out", **settings)  # type: ignore[arg-type]
    return Finished(options, run(options))


@pytest.fixture(scope="session")
def finished(tmp_path_factory: pytest.TempPathFactory) -> Finished:
    sample = Sample(seed=3)
    sample.add_people(80)
    return run_sample(sample, tmp_path_factory.mktemp("finished"))


@pytest.fixture(scope="session")
def study() -> Study:
    return load_study(OFFICIAL_STUDY)
