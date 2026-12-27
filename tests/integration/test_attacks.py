import pytest

from clinical_platform.attack import CaseResult, run_attacks
from clinical_platform.cli import OFFICIAL_STUDY


@pytest.fixture(scope="module")
def results() -> list[CaseResult]:
    return list(run_attacks(OFFICIAL_STUDY))


def test_every_attack_is_handled(results: list[CaseResult]) -> None:
    assert [r for r in results if not r.passed] == []
    assert {r.group for r in results} == {"Bad rows", "Bad queries", "Bad folders"}
