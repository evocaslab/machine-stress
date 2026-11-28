"""Small sysfs readers shared by the sensor modules."""

from pathlib import Path


def read_text(path: Path) -> str | None:
    """Return a stripped sysfs file, None when it does not exist; PermissionError and OSError propagate."""
    try:
        return path.read_text().strip()
    except FileNotFoundError:
        return None


def read_int(path: Path) -> int | None:
    """Return a sysfs integer, None when the file is missing or not a number; permission errors propagate."""
    text = read_text(path)
    try:
        return int(text) if text is not None else None
    except ValueError:
        return None


def reason(error: OSError, path: Path) -> str:
    """Return the words for an unreadable sysfs file, shown as the `reason` of an unavailable source."""
    if isinstance(error, PermissionError):
        return f"permission denied: {path}"
    return f"{path}: {error.strerror or error}"
