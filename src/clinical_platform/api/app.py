"""The HTTP API. It returns counts, names of things that can be asked about, and nothing else."""

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from clinical_platform.errors import StudyError
from clinical_platform.query.service import Answer, QueryService
from clinical_platform.query.spec import Study


class Step(BaseModel):
    label: str
    patients: int | None


class CountReply(BaseModel):
    """`patients` is null when the count is refused. The reason is deliberately not included."""

    title: str
    released: bool
    patients: int | None
    message: str
    funnel: list[Step]


def create_app(out_dir: Path, private_dir: Path, official: Study) -> FastAPI:
    service = QueryService(out_dir, private_dir)
    # Answered before anyone can ask anything else, so no later question can block it.
    official_answer = _reply(service.count(official))
    catalog = service.catalog()
    quality = _read_json(out_dir / "steward" / "quality_report.json")
    templates = Jinja2Templates(Path(__file__).parent / "templates")
    app = FastAPI(title="Mini Clinical Data Platform", version="1")

    @app.exception_handler(RequestValidationError)
    def bad_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # Say where the problem is without repeating what was sent.
        problems = [
            {"where": ".".join(map(str, e["loc"][1:])), "problem": e["msg"]} for e in error.errors()
        ]
        return JSONResponse({"problems": problems}, status_code=422)

    @app.exception_handler(StudyError)
    def bad_study(_: Request, error: StudyError) -> JSONResponse:
        return JSONResponse(
            {"problems": [{"where": "study", "problem": str(error)}]}, status_code=422
        )

    @app.exception_handler(Exception)
    def unexpected(_: Request, __: Exception) -> JSONResponse:
        problem = {"where": "server", "problem": "Something went wrong. No data was returned."}
        return JSONResponse({"problems": [problem]}, status_code=500)

    @app.post("/v1/count")
    def count(study: Study) -> CountReply:
        """Count the patients who match a study, or refuse."""
        return _reply(service.count(study))

    @app.get("/v1/catalog")
    def list_catalog() -> dict[str, list[dict[str, str | None]]]:
        """Diagnoses, drugs and labs that at least 10 patients have."""
        return catalog

    @app.get("/v1/quality")
    def data_quality() -> Any:
        """Rows read, kept and removed, and how many rows each rule affected."""
        return quality

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def screen(request: Request) -> HTMLResponse:
        attacks = _read_json(out_dir / "steward" / "attack_report.json")
        context = {
            "answer": official_answer,
            "official": official.model_dump(exclude_none=True),
            "catalog": catalog,
            "quality": quality,
            "attacks": attacks,
        }
        return templates.TemplateResponse(request, "screen.html", context)

    return app


def _reply(answer: Answer) -> CountReply:
    return CountReply(
        title=answer.title,
        released=answer.patients is not None,
        patients=answer.patients,
        message=answer.message,
        funnel=[Step(label=step.label, patients=step.patients) for step in answer.funnel],
    )


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
