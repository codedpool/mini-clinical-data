"""Changes that should not matter: whatever they are, the same patients must be found."""

import random
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from test_pipeline import cohort

from clinical_platform.query.spec import Study
from clinical_platform.sample import Sample
from conftest import run_sample


@settings(max_examples=6, deadline=None)
@given(seed=st.integers(0, 10_000), repeats=st.integers(0, 5))
def test_row_order_and_repeated_rows_change_nothing(study: Study, seed: int, repeats: int) -> None:
    with tempfile.TemporaryDirectory() as folder:
        found = []
        for messy in (False, True):
            sample = Sample(seed)
            sample.add_people(16)
            if messy:
                shuffler = random.Random(seed)  # noqa: S311 - only shuffles test rows
                for lines in sample._lines.values():
                    rows = lines[1:]
                    rows += rows[:repeats]
                    shuffler.shuffle(rows)
                    lines[1:] = rows
            found.append(cohort(run_sample(sample, Path(folder)), study))
        assert found[0] == found[1]
