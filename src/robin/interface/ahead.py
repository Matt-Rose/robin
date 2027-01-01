"""Works out what a voice sounds like before anybody asks, so he needn't wait for it.

    ahead = Ahead(model)
    ahead.begin(parts)       # as soon as they pause: they may have finished
    ahead.numbers(part)      # waits for it, if need be

It takes a fifteenth of the time that the voice took, which would be heard as a silence
before each answer. Whoever pauses may go on, so what's no longer wanted is dropped. One
part at a time, on a thread of its own: his ears go on meanwhile.
"""

from collections.abc import Callable, Hashable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor

from robin.interface.learnt import Numbers


class Ahead[Part: Hashable, Made]:
    def __init__(self, make: Callable[[Made], Numbers]) -> None:
        self._make = make
        self._thread = ThreadPoolExecutor(1, "voices")
        self._each: dict[Part, Future[Numbers]] = {}

    def begin(self, parts: Mapping[Part, Made]) -> None:
        """These, and none of the others."""
        for old in self._each.keys() - parts.keys():
            self._each.pop(old).cancel()
        for part, sound in parts.items():
            if part not in self._each:
                self._each[part] = self._thread.submit(self._make, sound)

    def numbers(self, part: Part) -> Numbers:
        return self._each[part].result()
