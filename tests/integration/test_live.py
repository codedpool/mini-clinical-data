import csv
import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clinical_platform.api.app import create_app
from clinical_platform.cli import OFFICIAL_STUDY
from clinical_platform.sample import INVENTED_NOTE, Sample
from conftest import Finished, run_sample

SENDER = {"X-Sender": "live-screen"}


@pytest.fixture
def done(tmp_path: Path) -> Finished:
    sample = Sample(seed=4)
    sample.add_people(60)
    return run_sample(sample, tmp_path)


def client(done: Finished, *, can_run: bool = True) -> TestClient:
    options = done.options
    app = create_app(
        options.out_dir, options.private_dir, OFFICIAL_STUDY, options if can_run else None
    )
    return TestClient(app)


def test_live_run_streams_the_real_pipeline_and_replaces_the_results(done: Finished) -> None:
    browser = client(done)
    before = done.options.out_dir.stat().st_ctime_ns
    reply = browser.post("/live/run", headers=SENDER)
    messages = [json.loads(line) for line in reply.text.splitlines()]
    steps = [message["step"] for message in messages]
    assert steps == ["start", *["read"] * 4, *["clean"] * 5, "private", "scan", "answer", "done"]
    read = {
        file: rows for m in messages if m["step"] == "read" for file, rows in m["counts"].items()
    }
    assert read == {f.file: f.read for f in done.report.files}
    assert messages[-2]["reply"]["patients"] == 15
    assert done.options.out_dir.stat().st_ctime_ns != before
    assert browser.get("/v1/quality").status_code == 200


def test_live_messages_hold_nothing_private(done: Finished) -> None:
    text = client(done).post("/live/run", headers=SENDER).text.lower()
    with (done.options.data_dir / "patients.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            assert row["Id"] not in text
            assert row["LAST"].lower() not in text


def test_small_rule_counts_are_hidden_from_everyone_but_the_data_owner(tmp_path: Path) -> None:
    sample = Sample(seed=4)
    sample.add_people(60)
    sample.patient(date(1970, 5, 17), RACE="rare")
    browser = client(run_sample(sample, tmp_path))
    text = browser.post("/live/run", headers=SENDER).text
    cleaned = [m["counts"] for m in map(json.loads, text.splitlines()) if m["step"] == "clean"]
    assert cleaned[-1]["rare_race_grouped"] is None
    for quality in (
        browser.get("/v1/quality").json(),
        browser.get("/live/facts").json()["quality"],
    ):
        shown = {rule["name"]: rule["rows"] for rule in quality["rules"]}
        assert shown["rare_race_grouped"] is None
        assert shown["impossible_date"] == 0
        assert "rows_by_file" not in quality["rules"][0]


def test_attacks_stream_and_are_saved(done: Finished) -> None:
    browser = client(done, can_run=False)
    messages = [
        json.loads(line) for line in browser.post("/live/attacks", headers=SENDER).text.splitlines()
    ]
    attacks = [message for message in messages if message["step"] == "attack"]
    assert attacks
    assert all(attack["passed"] for attack in attacks)
    saved = browser.get("/live/facts").json()["attacks"]
    assert [attack["attack"] for attack in saved] == [attack["attack"] for attack in attacks]


def test_other_websites_cannot_start_anything(done: Finished) -> None:
    browser = client(done)
    assert browser.post("/live/run").status_code == 403
    assert browser.post("/live/attacks").status_code == 403


def test_without_a_data_folder_the_pipeline_cannot_be_started(done: Finished) -> None:
    assert client(done, can_run=False).post("/live/run", headers=SENDER).status_code == 409


def test_screen_is_told_when_the_patients_are_invented(done: Finished) -> None:
    assert client(done).get("/live/facts").json()["invented"] is True
    (done.options.data_dir / INVENTED_NOTE).unlink()
    assert client(done).get("/live/facts").json()["invented"] is False
