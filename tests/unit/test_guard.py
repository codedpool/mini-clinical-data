from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from clinical_platform.query.guard import Guard, Reason

EVERYONE = frozenset(f"P{i}" for i in range(200))


def people(start: int, stop: int) -> frozenset[str]:
    return frozenset(f"P{i}" for i in range(start, stop))


@pytest.fixture
def guard(tmp_path: Path) -> Guard:
    return Guard(tmp_path / "ledger.sqlite", "dataset")


@pytest.mark.parametrize(
    ("size", "reason"),
    [
        (0, Reason.SMALL_GROUP),
        (9, Reason.SMALL_GROUP),
        (10, None),
        (190, None),
        (191, Reason.FEW_LEFT_OUT),
        (200, None),
    ],
)
def test_limits_on_one_count(guard: Guard, size: int, reason: Reason | None) -> None:
    assert guard.review(people(0, size), EVERYONE) == reason


@pytest.mark.parametrize(
    ("second", "reason"),
    [
        (people(0, 50), None),  # the same question again gives the same answer
        (people(0, 51), Reason.TOO_CLOSE),
        (people(0, 59), Reason.TOO_CLOSE),
        (people(0, 60), None),
        (people(1, 51), Reason.TOO_CLOSE),  # same size, two different people
        (people(100, 150), None),
    ],
)
def test_limits_between_two_counts(
    guard: Guard, second: frozenset[str], reason: Reason | None
) -> None:
    assert guard.review(people(0, 50), EVERYONE) is None
    assert guard.review(second, EVERYONE) == reason


def test_ledger_survives_a_restart_and_is_separate_per_dataset(tmp_path: Path) -> None:
    ledger = tmp_path / "ledger.sqlite"
    Guard(ledger, "one").review(people(0, 50), EVERYONE)
    assert Guard(ledger, "one").review(people(0, 51), EVERYONE) == Reason.TOO_CLOSE
    assert Guard(ledger, "two").review(people(0, 51), EVERYONE) is None


def test_simultaneous_questions_cannot_both_slip_past(guard: Guard) -> None:
    cohorts = [people(0, 50 + i) for i in range(8)]
    with ThreadPoolExecutor(8) as pool:
        replies = list(pool.map(lambda c: guard.review(c, EVERYONE), cohorts))
    assert replies.count(None) == 1
