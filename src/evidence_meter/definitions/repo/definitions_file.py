"""Read the private definitions file with `tomllib` (F1 ADR 0005); never writes it."""

import tomllib
from pathlib import Path
from typing import Any


class DefinitionsFileError(ValueError):
    """The definitions file exists but is malformed: a usage error, not a refusal (F1 ADR 0007)."""


def read(path: Path) -> dict[str, Any] | None:
    """Return the parsed file, or None when it is absent."""
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except FileNotFoundError:
        return None
    except tomllib.TOMLDecodeError as error:
        raise DefinitionsFileError(f"the definitions file is not valid TOML: {error}") from error
