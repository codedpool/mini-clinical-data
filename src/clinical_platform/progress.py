"""Live progress of a run. Events carry step names and row counts, never values from the data."""

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    step: str
    seconds: float
    counts: Mapping[str, int]


Listener = Callable[[Event], None]


class Progress:
    """Tells a listener, if there is one, that a step has just finished."""

    def __init__(self, listener: Listener | None = None) -> None:
        self._listener = listener
        self._started = time.perf_counter()

    def finished(self, step: str, counts: Mapping[str, int] | None = None) -> None:
        if self._listener:
            seconds = round(time.perf_counter() - self._started, 2)
            self._listener(Event(step, seconds, counts or {}))
