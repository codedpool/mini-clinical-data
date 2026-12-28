"""Runs the real pipeline and the real attacks for the live screen, streaming what happens.

The browser can only press start. Which folder is read and where results go is fixed when the
server starts.
"""

import json
import queue
import threading
from collections.abc import Callable, Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import StreamingResponse

from clinical_platform import pipeline
from clinical_platform.api.desk import Desk
from clinical_platform.attack import run_attacks, save_report
from clinical_platform.errors import PlatformError
from clinical_platform.ingest import REQUIRED_COLUMNS
from clinical_platform.progress import Event
from clinical_platform.quality import shareable
from clinical_platform.sample import is_invented

Message = dict[str, Any]
Send = Callable[[Message], None]


def live_routes(desk: Desk, study_path: Path, options: pipeline.RunOptions | None) -> APIRouter:
    router = APIRouter(prefix="/live", include_in_schema=False)
    busy = threading.Lock()

    def start(work: Callable[[Send], None], sender: str | None) -> StreamingResponse:
        # Other websites cannot add this header, so they cannot start work on this machine.
        if sender != "live-screen":
            raise HTTPException(403, "Start this from the live screen.")
        if not busy.acquire(blocking=False):
            raise HTTPException(409, "Something is already running. Wait for it to finish.")
        messages = _start(work, busy)
        return StreamingResponse(_lines(messages), media_type="application/x-ndjson")

    @router.get("/facts")
    def facts() -> Message:
        """Everything the screen needs to open."""
        return {
            "can_run": options is not None,
            "invented": options is not None and is_invented(options.data_dir),
            "official": desk.official.model_dump(exclude_none=True),
            "answer": desk.official_answer.model_dump(),
            "quality": desk.quality(),
            "attacks": desk.report("attack_report"),
            "catalog": desk.catalog,
        }

    @router.post("/run")
    def run(x_sender: Annotated[str | None, Header()] = None) -> StreamingResponse:
        if options is None:
            raise HTTPException(409, "Start the server with --data to run the pipeline from here.")

        def work(send: Send) -> None:
            send({"step": "start", "counts": _approximate_rows(options.data_dir)})
            pipeline.run(options, lambda event: send(_message(event)), desk.let_go())
            send({"step": "answer", "reply": desk.official_answer.model_dump()})

        return start(work, x_sender)

    @router.post("/attacks")
    def attacks(x_sender: Annotated[str | None, Header()] = None) -> StreamingResponse:
        def work(send: Send) -> None:
            results = []
            for result in run_attacks(study_path):
                results.append(result)
                send({"step": "attack", **result.as_dict()})
            save_report(results, desk.out_dir)

        return start(work, x_sender)

    return router


def _start(work: Callable[[Send], None], busy: threading.Lock) -> "queue.Queue[Message | None]":
    """Do the work in the background. It finishes, and frees the lock, even if nobody listens."""
    messages: queue.Queue[Message | None] = queue.Queue()

    def background() -> None:
        try:
            work(messages.put)
            messages.put({"step": "done"})
        except PlatformError as error:
            messages.put({"step": "error", "message": str(error)})
        except Exception:
            messages.put({"step": "error", "message": "Something went wrong. Nothing was shown."})
        finally:
            busy.release()
            messages.put(None)

    threading.Thread(target=background, daemon=True).start()
    return messages


def _lines(messages: "queue.Queue[Message | None]") -> Iterator[str]:
    """Pass on each message the moment it is sent."""
    while (message := messages.get()) is not None:
        yield json.dumps(message) + "\n"


def _message(event: Event) -> Message:
    message = asdict(event)
    if event.step == "clean":
        message["counts"] = {rule: shareable(rows) for rule, rows in event.counts.items()}
    return message


def _approximate_rows(data_dir: Path) -> dict[str, int]:
    """Quick line counts, only used to choose how many rows one dot stands for."""
    rows = {}
    for name in REQUIRED_COLUMNS:
        path = data_dir / f"{name}.csv"
        rows[name] = 0
        if path.is_file():
            with path.open("rb") as file:
                while block := file.read(1 << 22):
                    rows[name] += block.count(b"\n")
    return rows
