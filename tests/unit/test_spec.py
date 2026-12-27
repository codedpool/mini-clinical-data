import pytest
from pydantic import ValidationError

from clinical_platform.query.spec import Study

DIABETES = {"condition": {"codes": ["44054006"]}}


@pytest.mark.parametrize(
    "study",
    [
        {"title": "nothing asked"},
        {"title": "sql", "all_of": [{"condition": {"codes": ["1'; DROP TABLE patient"]}}]},
        {"title": "unknown field", "all_of": [DIABETES], "show": "patient_id"},
        {"title": "timing without start", "all_of": [DIABETES | {"when": "after"}]},
        {"title": "age without start", "all_of": [DIABETES], "age_at_start": {"min": 18}},
        {"title": "two kinds", "all_of": [DIABETES | {"drug": {"ingredient": "metformin"}}]},
        {"title": "empty person", "all_of": [{"person": {}}]},
        {"title": "blank person", "all_of": [{"person": {"sex": None}}]},
        {
            "title": "empty age",
            "start_event": {"drug": {"ingredient": "metformin"}},
            "age_at_start": {},
        },
    ],
    ids=lambda study: str(study["title"]),
)
def test_bad_studies_are_refused(study: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        Study.model_validate(study)
