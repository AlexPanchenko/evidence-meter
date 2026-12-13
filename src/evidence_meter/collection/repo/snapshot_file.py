"""Read a snapshot file once as JSON (F1 ADR 0003)."""

import json
from pathlib import Path
from typing import Any


class SnapshotFileError(ValueError):
    """The file cannot be read or is not JSON; the message names no issue key."""


def read(path: Path) -> Any:
    try:
        return json.loads(path.read_bytes())
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SnapshotFileError("the file is unreadable or not JSON") from error
