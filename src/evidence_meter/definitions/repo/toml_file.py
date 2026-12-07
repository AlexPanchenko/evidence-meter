"""Read the private definitions file with `tomllib` (F1 ADR 0005). Reads only; never writes it.

The path comes from the caller (`platform.config`); this module never picks a default location.
"""

from pathlib import Path
from typing import Any


class DefinitionsFileInvalid(ValueError):
    """The definitions file exists but is not valid TOML or not the expected shape.

    A usage error (exit 2 in the CLI), not a refusal: it carries no refusal code (F1 ADR 0007).
    """


def read(path: Path) -> dict[str, Any] | None:
    """Return the parsed TOML document at `path`, or None when the file does not exist.

    Raises `DefinitionsFileInvalid` when the file is not valid TOML.
    """
    raise NotImplementedError
