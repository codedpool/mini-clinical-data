"""Errors that are safe to show anyone. Messages never contain values from the data."""


class PlatformError(Exception):
    """Base class for every problem we expect and explain."""


class LayoutError(PlatformError):
    """The data folder does not have the files or columns we need."""


class KeyProblem(PlatformError):
    """The secret key is missing, too short or stored somewhere unsafe."""


class ReconciliationError(PlatformError):
    """Rows went missing without a recorded reason."""


class LeakError(PlatformError):
    """An identifying value was found in an output."""


class StudyError(PlatformError):
    """A study definition is not valid."""
