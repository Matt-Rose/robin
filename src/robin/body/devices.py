"""What the main loop asks of his microphones and cameras. The real ones are in wake.py
and eyes.py, and the simulator has others."""

from dataclasses import dataclass, field
from typing import Protocol as Interface

from robin.body.gate import Picture
from robin.body.wire import Eye, Sound


@dataclass(frozen=True)
class Heard:
    sound: list[Sound] = field(default_factory=list[Sound])
    speech: bool = False  # is somebody speaking? The sound chip's own opinion
    name: float | None = None  # when somebody finished saying his name
    direction: float | None = None  # where that came from
    score: float = 0
    chip: bool = True  # does the sound chip answer?
    flat: bool = False  # perfect silence: the board is there, its microphones aren't


class Microphones(Interface):
    def read(self, awake: bool, /) -> Heard | None: ...  # None: they've gone


class Cameras(Interface):
    def watch(self, eye: Eye | None, /) -> None: ...  # the others are closed
    def still(self, eye: Eye, /) -> None: ...
    def give_up(self) -> None: ...  # stop taking a still, and close that camera
    def read(self) -> list[Picture]: ...
    def missing(self) -> set[Eye]: ...
