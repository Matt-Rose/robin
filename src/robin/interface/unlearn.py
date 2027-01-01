"""Has him forget a voice or a face. For whose_voice.py, enrol.py and visitors.py."""

from pathlib import Path


def unlearn(folder: Path, name: str) -> bool:
    """Was there anything? `name` is an id or a number, and was looked at already.

    `folder` has one for each model that he ever learnt them with. All of them count,
    because numbers from an old one say who somebody is just as well."""
    found = [*folder.glob(f"*/{name}.*")]
    for file in found:
        file.unlink(missing_ok=True)
    return bool(found)
