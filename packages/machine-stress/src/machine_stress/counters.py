"""Energy counter maths: the difference of two reads across a wrap, and watts from it."""

from typing import Final

MICRO: Final = 1e6


def counter_delta(prev: int, cur: int, max_range: int | None) -> int | None:
    """Return the energy between two counter reads in the counter's unit, across one wrap; None when unknowable."""
    if cur >= prev:
        return cur - prev
    if max_range is not None and max_range > 0 and prev <= max_range:
        return cur + max_range - prev  # the counter wrapped once: it counts up to max_range, then starts at 0
    return None  # no range to wrap by (a reset): the interval is skipped, never guessed


def watts(delta_uj: int, seconds: float) -> float | None:
    """Return watts for an energy delta in microjoules over SECONDS; None for a zero or negative interval."""
    return delta_uj / MICRO / seconds if seconds > 0 else None
