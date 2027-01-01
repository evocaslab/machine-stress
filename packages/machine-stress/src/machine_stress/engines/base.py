"""What the run loop needs from a load generator, and the error a bad request raises."""

from typing import Protocol


class EngineError(Exception):
    """A load cannot be built or started as asked (missing binary, no model, no image)."""


class Load(Protocol):
    """A load generator the run loop starts, watches and stops."""

    name: str
    error: str | None  # why it ended early, when it knows

    def start(self) -> None:
        """Start the load."""
        ...

    def alive(self) -> bool:
        """Return True while the load runs."""
        ...

    def stop(self) -> None:
        """Stop the load in every case."""
        ...
