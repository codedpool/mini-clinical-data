from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clinical_platform.api.app import create_app
from clinical_platform.cli import OFFICIAL_STUDY
from clinical_platform.query.service import REFUSAL, QueryService
from clinical_platform.query.spec import Study
from conftest import Finished


@pytest.fixture
def client(finished: Finished, tmp_path: Path) -> TestClient:
    return TestClient(create_app(finished.options.out_dir, tmp_path / "private", OFFICIAL_STUDY))


def test_gives_the_same_answer_as_the_command_line(
    client: TestClient, finished: Finished, study: Study, tmp_path: Path
) -> None:
    service = QueryService(finished.options.out_dir, tmp_path / "other")
    expected = service.count(study).patients
    service.close()
    reply = client.post("/v1/count", json=study.model_dump(exclude_none=True)).json()
    assert reply["patients"] == expected
    assert reply["released"]


def test_every_refusal_looks_the_same(client: TestClient) -> None:
    nobody = {"title": "t", "all_of": [{"condition": {"codes": ["0000"]}}]}
    a_few = {"title": "t", "all_of": [{"lab": {"code": "4548-4", "above": 9.3}}]}
    replies = [client.post("/v1/count", json=study).json() for study in (nobody, a_few)]
    assert replies[0] == replies[1]
    assert replies[0] == {
        "title": "t",
        "released": False,
        "patients": None,
        "message": REFUSAL,
        "funnel": [],
    }


def test_errors_do_not_repeat_what_was_sent(client: TestClient) -> None:
    reply = client.post("/v1/count", json={"title": "t", "ssn": "999-12-3456"})
    assert reply.status_code == 422
    assert "999-12-3456" not in reply.text


def test_limits_in_the_wrong_unit_are_refused(client: TestClient) -> None:
    lab = {"code": "4548-4", "unit": "mmol/mol", "above": 39}
    reply = client.post("/v1/count", json={"title": "t", "all_of": [{"lab": lab}]})
    assert reply.status_code == 422
    assert "stored in %" in reply.text


def test_no_page_shows_an_individual(client: TestClient) -> None:
    for path in (
        "/",
        "/results",
        "/live/facts",
        "/v1/catalog",
        "/v1/quality",
        "/health",
        "/openapi.json",
    ):
        reply = client.get(path)
        assert reply.status_code == 200
        assert "PT-" not in reply.text
