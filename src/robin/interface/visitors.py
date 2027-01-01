"""The visitors whom he has learnt (order 98): a file of their voice and one of their
face each, named by their number and by nothing else.

    visitors = Kept(record)
    visitors.may_know(people)           # from the mind, which has their names
    visitors.keep(number, voice, face)  # after a lesson

**Only those in the list that the mind gave last are known,** and whatever is kept of
anybody else is deleted. Before it has given one he knows nobody, and nothing goes.

Who they are is the mind's to keep. So these files say nothing by themselves.
"""

from collections.abc import Sequence
from pathlib import Path

import numpy as np

from robin.between import Standing, Visitor
from robin.interface import faces, whose_voice
from robin.interface.learnt import Learnt, Numbers

FOLDER = "visitors"  # beside his record


class Kept:
    def __init__(self, record: Path) -> None:
        folder = record / FOLDER
        self._voices = folder / whose_voice.MODEL
        self._faces = folder / faces.MODEL
        self._people: dict[int, Visitor] = {}
        self._known({})

    def _known(self, people: dict[int, Visitor]) -> None:
        self._people = people
        now = [x for x in people.values() if x.standing is not Standing.WAITS]
        names = {str(x.number): x.name for x in now}
        self.voices = Learnt(self._voices, names)
        self.faces = Learnt(self._faces, names)
        self.children = frozenset(x.name for x in now if x.child)
        # No adult has said that it's them, so nothing serious may go by it.
        self.unsaid = frozenset(x.name for x in now if x.standing is not Standing.YES)

    def may_know(self, people: Sequence[Visitor]) -> None:
        """Whoever isn't in it isn't known from here on, even if a file won't go."""
        self._known({x.number: x for x in people})
        for folder in (self._voices, self._faces):
            for file in folder.glob("*"):
                if file.stem not in map(str, self._people):
                    file.unlink(missing_ok=True)

    def given(self, number: int) -> bool:
        return number in self._people

    def keep(self, number: int, voice: Numbers, face: Numbers | None) -> None:
        """Both, or neither: what was there before goes first."""
        if not self.given(number):
            raise KeyError("nobody has that number")
        self.forget(number)
        try:
            _save(self._voices, number, voice)
            if face is not None:
                _save(self._faces, number, face)
        except BaseException:
            self.forget(number)
            raise

    def forget(self, number: int) -> None:
        for folder in (self._voices, self._faces):
            for file in folder.glob(f"{number}.*"):
                file.unlink(missing_ok=True)


def _save(folder: Path, number: int, numbers: Numbers) -> None:
    """Whole, or not at all. The folder is for its owner only, before anything is in
    it."""
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder.mkdir(mode=0o700, exist_ok=True)
    part = folder / f"{number}.part.npy"
    part.touch(mode=0o600)
    np.save(part, numbers, allow_pickle=False)
    part.replace(folder / f"{number}.npy")
