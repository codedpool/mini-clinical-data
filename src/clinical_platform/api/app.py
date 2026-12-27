"""The web server: a counting API, the live screen and the results page."""

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from clinical_platform.api.desk import CountReply, Desk
from clinical_platform.api.live import live_routes
from clinical_platform.errors import StudyError
from clinical_platform.pipeline import RunOptions
from clinical_platform.query.spec import Study, load_study

STATIC = Path(__file__).parent / "static"


def create_app(
    out_dir: Path, private_dir: Path, study_path: Path, options: RunOptions | None = None
) -> FastAPI:
    """`options` lets the live screen run the pipeline. Without it the screen can only replay."""
    desk = Desk(out_dir, private_dir, load_study(study_path))
    app = FastAPI(title="Mini Clinical Data Platform", version="1")
    _add_safe_errors(app)
    _add_api(app, desk)
    _add_pages(app)
    app.include_router(live_routes(desk, study_path, options))
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def _add_safe_errors(app: FastAPI) -> None:
    def problems(status: int, *found: dict[str, str]) -> JSONResponse:
        return JSONResponse({"problems": list(found)}, status_code=status)

    @app.exception_handler(RequestValidationError)
    def bad_request(_: Request, error: RequestValidationError) -> JSONResponse:
        # Say where the problem is without repeating what was sent.
        found = [
            {"where": ".".join(map(str, e["loc"][1:])), "problem": e["msg"]} for e in error.errors()
        ]
        return problems(422, *found)

    @app.exception_handler(StudyError)
    def bad_study(_: Request, error: StudyError) -> JSONResponse:
        return problems(422, {"where": "study", "problem": str(error)})

    @app.exception_handler(Exception)
    def unexpected(_: Request, __: Exception) -> JSONResponse:
        text = "Something went wrong. No data was returned."
        return problems(500, {"where": "server", "problem": text})


def _add_api(app: FastAPI, desk: Desk) -> None:
    @app.post("/v1/count")
    def count(study: Study) -> CountReply:
        """Count the patients who match a study, or refuse."""
        return desk.count(study)

    @app.get("/v1/catalog")
    def list_catalog() -> dict[str, list[dict[str, str | None]]]:
        """Diagnoses, drugs and labs that at least 10 patients have."""
        return desk.catalog

    @app.get("/v1/quality")
    def data_quality() -> Any:
        """Rows read, kept and removed, and how many rows each rule affected."""
        return desk.quality()

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}


def _add_pages(app: FastAPI) -> None:
    """Both pages are the same built React app (see /frontend), which reads the address itself."""

    @app.get("/", include_in_schema=False)
    @app.get("/results", include_in_schema=False)
    def page() -> FileResponse:
        # Always ask again, so a rebuilt page never points at files that are gone.
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})
