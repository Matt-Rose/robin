"""The fixed lines, in his voice, made beforehand. So he can still say them when there's
no network, and when the models of his voice won't start.

    lines = ready(home.lines, names, HIS, FOLDER, load)
    lines[Line.QUIET].named, lines[Line.QUIET].sound    # for `Speak` and `Voice`

They're kept outside this repository, for their owner only: a line may be private. Each
file's name stands for everything that its sound depends on. So if the words, how a name
is said, the voice or the effect change, he makes them again when he next starts.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from robin.agent.private import Line
from robin.agent.voice import CHEST, Chest, Choice, Voice, named

FOLDER = Path("~/Library/Application Support/robin/lines")
MAKER = 1  # add one when a change to the programs that make his voice changes its sound


@dataclass(frozen=True)
class Made:
    words: str
    named: bool  # what wakes him is in it, so nobody may wake him by it
    sound: bytes  # 16 bits at VOICE_RATE


def _name(
    words: str, names: Mapping[str, str], choice: Choice, chest: Chest, maker: int
) -> str:
    parts = maker, words, sorted(names.items()), asdict(choice), asdict(choice.recipe)
    all_of_it = json.dumps([*parts, asdict(chest)])
    return hashlib.sha256(all_of_it.encode()).hexdigest()


def ready(
    lines: Mapping[Line, str],
    names: Mapping[str, str],  # how they're said, as for `Sounds`
    choice: Choice,
    folder: Path,
    load: Callable[[], Voice],  # only asked for if one of them has to be made
    chest: Chest = CHEST,
    maker: int = MAKER,
) -> Mapping[Line, Made]:
    """All of them. Unsayable, if one can't be said: then he mustn't start."""
    folder = folder.expanduser()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    voice: Voice | None = None
    out: dict[Line, Made] = {}
    wanted: set[Path] = set()
    for line, words in lines.items():
        path = folder / _name(words, names, choice, chest, maker)
        wanted.add(path)
        if not path.exists():
            voice = voice or load()
            _keep(path, b"".join(voice.say(words).pieces))
        out[line] = Made(words, named(words), path.read_bytes())
    for old in folder.iterdir():
        if old not in wanted:
            old.unlink()
    return out


def _keep(path: Path, sound: bytes) -> None:
    """Whole, or not at all: half of one would be played for good."""
    part = path.with_suffix(".part")
    part.touch(mode=0o600)
    part.write_bytes(sound)
    part.replace(path)
