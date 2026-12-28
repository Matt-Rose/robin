"""Records what he says when the Mac can't be reached, for the Pi's card. For an adult.

    pixi run interface-record

Run it again whenever his voice or the words change, and then make him a new card, as an
update doesn't bring them. Nothing notices that a recording is old. The words are the
mind's (agent/prompts/unasked.toml), so it starts in joined.py. The Pi plays them just
as they are: body/README.md, "His battery".
"""

import argparse
import os
import wave
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from robin.body.wire import VOICE_RATE
from robin.interface.voice import HIS, Voice

CARD = Path("~/.config/robin/card")
LONGEST = 20.0  # s. The Pi switches itself off after that, in mid-word


class Refused(Exception):
    """Its text is for the adult."""


def record(lines: Mapping[str, str], voice: Voice, folder: Path) -> dict[str, float]:
    """A file for each, and how long it is, in s. None is written if one won't do."""
    made: dict[str, bytes] = {}
    for name, words in lines.items():
        saying = voice.say(words)
        if saying.named:
            # Nobody tells the Pi that this one has it, so he'd wake himself.
            raise Refused(f"{name}: what wakes him is in it, so nothing was recorded.")
        made[name] = b"".join(saying.pieces)
        if len(made[name]) > LONGEST * VOICE_RATE * 2:
            raise Refused(f"{name}: it's longer than {LONGEST:.0f} s.")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name, sound in made.items():
        new = folder / f"{name}.new"
        new.unlink(missing_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        with os.fdopen(os.open(new, flags, 0o600), "wb") as f, wave.open(f, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(VOICE_RATE)
            w.writeframes(sound)
        new.replace(folder / f"{name}.wav")
    return {name: len(sound) / 2 / VOICE_RATE for name, sound in made.items()}


def his() -> Voice:
    from robin.interface.voice_models import load_sounds, load_voice

    try:
        return load_voice(HIS, load_sounds({}))
    except FileNotFoundError:
        raise Refused("His voice isn't here. First: pixi run interface-fetch") from None


def main(
    lines: Mapping[str, str], argv: Sequence[str], load: Callable[[], Voice] = his
) -> str:
    """What went wrong, or ""."""
    p = argparse.ArgumentParser("interface-record", description=__doc__)
    p.add_argument("--folder", type=Path, default=CARD, help="the card's private one")
    folder = p.parse_args(argv).folder.expanduser()
    try:
        for name, seconds in record(lines, load(), folder).items():
            print(f"{folder / name}.wav, {seconds:.1f} s: {lines[name]}")
    except (Refused, OSError) as e:
        return str(e)
    return ""
