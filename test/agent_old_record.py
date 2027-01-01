"""His record as an older program would have left it."""

import pytest

from robin.agent import tables


def writes_version(m: pytest.MonkeyPatch, version: int) -> None:
    """From now on a new record is made as that version was."""
    m.setattr(tables, "SINCE", {v: x for v, x in tables.SINCE.items() if v <= version})
    m.setattr(tables, "VERSION", version)
