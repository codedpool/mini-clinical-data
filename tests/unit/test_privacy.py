from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinical_platform.errors import KeyProblem
from clinical_platform.privacy import MAX_SHIFT_DAYS, Pseudonymizer, load_key

KEY, OTHER_KEY = b"a" * 32, b"b" * 32


def test_ids_are_stable_and_depend_on_the_key() -> None:
    first = Pseudonymizer(KEY).made_up_id("patient", "raw-id")
    assert first == Pseudonymizer(KEY).made_up_id("patient", "raw-id")
    assert first != Pseudonymizer(OTHER_KEY).made_up_id("patient", "raw-id")
    assert "raw-id" not in first


def test_the_same_value_gets_unrelated_ids_for_different_purposes() -> None:
    maker = Pseudonymizer(KEY)
    assert maker.made_up_id("patient", "x")[3:] != maker.made_up_id("encounter", "x")[3:]


@given(st.text())
def test_every_patient_moves_by_1_to_365_days(raw: str) -> None:
    assert 1 <= abs(Pseudonymizer(KEY).shift_days(raw)) <= MAX_SHIFT_DAYS


def test_short_keys_are_refused() -> None:
    with pytest.raises(KeyProblem):
        Pseudonymizer(b"short")


def test_key_is_created_once_and_never_inside_the_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("CLINICAL_KEY", raising=False)
    assert load_key(tmp_path / "private") == load_key(tmp_path / "private")
    with pytest.raises(KeyProblem):
        load_key(tmp_path / "out" / "private", tmp_path / "out")
