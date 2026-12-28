"""The fixed lines, in his voice, made beforehand. So he can still say them when there's
no network, and when the models of his voice won't start.

    lines = ready(home.lines, names, HIS, FOLDER, load)
    lines[Line.QUIET].named, lines[Line.QUIET].sound    # for `Speak` and `Voice`

The names of the lines can be anything. That folder is for one set of them: whatever
isn't among them is deleted.

They're kept outside this repository, for their owner only: a line may be private. Each
file's name stands for everything that its sound depends on. So if the words, how a name
is said, the voice or the effect change, he makes them again when he next starts. And so
he does if a program that makes his voice changes at all, or a model: nobody has to
remember to say so. If only a comment changed, that costs a few seconds.
"""

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from robin.interface.voice import CHEST, Chest, Choice, Voice

FOLDER = Path("~/Library/Application Support/robin/lines")
PROGRAMS = "figures", "sounds", "voice", "voice_models", "kokoro", "fetch"
# Only a new version of a library that changes his sound isn't noticed: then add one.
LIBRARIES = 1
WAKES = ".wakes"  # ends the name of a file with what wakes him in it


@dataclass(frozen=True)
class Made:
    words: str
    named: bool  # what wakes him is in it, so nobody may wake him by it
    sound: bytes  # 16 bits at VOICE_RATE


def maker(folder: Path = Path(__file__).parent) -> str:
    """What makes his voice: the programs, which name their models by their hashes."""
    all_of_it = hashlib.sha256(str(LIBRARIES).encode())
    for name in PROGRAMS:
        all_of_it.update((folder / f"{name}.py").read_bytes())
    return all_of_it.hexdigest()


def _name(
    words: str, names: Mapping[str, str], choice: Choice, chest: Chest, maker: str
) -> str:
    parts = maker, words, sorted(names.items()), asdict(choice), asdict(choice.recipe)
    all_of_it = json.dumps([*parts, asdict(chest)])
    return hashlib.sha256(all_of_it.encode()).hexdigest()


def ready[K](
    lines: Mapping[K, str],
    names: Mapping[str, str],  # how they're said, as for `Sounds`
    choice: Choice,
    folder: Path,
    load: Callable[[], Voice],  # only asked for if one of them has to be made
    chest: Chest = CHEST,
    made_by: str | None = None,  # maker()
) -> Mapping[K, Made]:
    """All of them. Unsayable, if one can't be said: then he mustn't start."""
    folder = folder.expanduser()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    made_by = made_by or maker()
    voice: Voice | None = None
    out: dict[K, Made] = {}
    wanted: set[Path] = set()
    for line, words in lines.items():
        name = _name(words, names, choice, chest, made_by)
        path = next(folder.glob(f"{name}*"), None)
        if path is None:
            voice = voice or load()
            saying = voice.say(words)
            path = folder / (name + WAKES * saying.named)
            _keep(path, b"".join(saying.pieces))
        wanted.add(path)
        out[line] = Made(words, path.name.endswith(WAKES), path.read_bytes())
    for old in folder.iterdir():
        if old not in wanted:
            old.unlink()
    return out


def _keep(path: Path, sound: bytes) -> None:
    """Whole, or not at all: half of one would be played for good."""
    part = path.with_name("part")
    part.touch(mode=0o600)
    part.write_bytes(sound)
    part.replace(path)
