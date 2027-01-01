"""His senses on a pretend clock, with a pretend body, voice, ears and mind.

    async def f(t: Trial) -> None:
        t.body.call()
        t.body.hear("what is a snail")
        await t.settle()
        assert t.heard() == ["A snail is an animal."]

    trial(tmp_path, f)

What he says is a sound that stands for its sentence, so `heard` knows which sentences
came out of the speaker, and `seconds` how much of each."""

import asyncio
import os
import random
import tempfile
from collections.abc import Awaitable, Callable, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta
from itertools import groupby
from pathlib import Path
from typing import Any

import numpy as np
from clockwork import START, Loop, run
from interface_body import LATE, PretendBody
from interface_ears import Ears
from interface_lens import LENSES
from interface_sim import PretendMind

from robin.between import (
    Gone,
    Heard,
    News,
    Said,
    Signed,
    Spoken,
    Still,
    Unsayable,
    Unsigned,
    Woken,
)
from robin.body.mac import Connected
from robin.body.wire import VOICE_RATE, Eye, Look, Stay
from robin.interface.glance import Glance
from robin.interface.hearing import Hearing
from robin.interface.legs import HisLegs
from robin.interface.lines import Made
from robin.interface.senses import HisSenses, Parts, Sight
from robin.interface.voice import Saying

LETTER = 0.05  # s that he takes over each
SLOW = {
    "ears": 0.02,
    "voice": 0.05,
    "eyes": 0.05,
    "sight": 0.05,
}  # s for each thing that they do
LOOKS = {
    "listening": Look(pace=0.2),
    "thinking": Look(pace=0.4),
    "speaking": Look(pace=0.6),
    "pleased": Look(brows=(5, 5)),
}


class PretendVoice:
    """Each sentence is a sound of one level, which is all its own."""

    def __init__(self) -> None:
        self.sentences: list[str] = []
        self.asked: list[str] = []  # all of them in order, and each as often as it was
        self.breaks: str = ""  # a word at which it crashes, half way
        self.refuses = ""  # one that it can't say

    def say(self, words: str, before: str = "") -> Saying:
        if self.refuses and self.refuses in words:
            raise Unsayable(self.refuses)
        self.asked.append(words)
        if words not in self.sentences:
            self.sentences.append(words)
        return Saying("Hello Robin" in words, (), self._pieces(words))

    def sound(self, words: str) -> bytes:
        level = self.sentences.index(words) + 1
        n = round(len(words) * LETTER * VOICE_RATE)
        return np.full(n, level, "<i2").tobytes()

    def _pieces(self, words: str) -> Iterator[bytes]:
        all_of_it = self.sound(words)
        yield b""  # as the real one may, at first
        yield all_of_it[:19200]
        if self.breaks and self.breaks in words:
            raise RuntimeError("the voice crashed")
        yield all_of_it[19200:]  # which is more than one message may hold


class Talker:
    """A mind that thinks of nothing. It keeps to between.py, and answers each Said with
    whatever sentences `answer` gives."""

    THINKS = 0.6  # s before its first sentence, and between two

    def __init__(self, senses: HisSenses, mind: PretendMind) -> None:
        self.senses, self.mind = senses, mind
        self.mouth = senses.mouth(mind.signs, ("pleased",))
        self.answer: Callable[[Said], list[str]] = lambda s: [f"You said {s.words}."]
        self.news: list[tuple[float, News]] = []
        self.each: list[News] = []  # the same, without when
        self.asks = True  # it says when an answer is over
        self.stays = True  # it wants a conversation when he's called
        self.forgets = False  # it never says whether it does
        self.wants: list[tuple[float, bool]] = []  # when it said so
        self.unsayable: list[str] = []
        self.said: list[Signed] = []  # all that the mouth took
        self._answering: asyncio.Task[None] | None = None

    async def run(self) -> None:
        async for one in self.senses.news():
            self.news.append((asyncio.get_running_loop().time(), one))
            self.each.append(one)
            match one:
                case Woken():
                    self._drop()
                    self.wants_it(self.stays)
                case Said():
                    self._drop()
                    self._answering = asyncio.create_task(self._answer(one))
                case Gone():
                    self._drop()
                    self.wants.append((self.news[-1][0], False))
                case _:
                    pass

    def wants_it(self, yes: bool) -> None:
        if self.forgets:
            return
        self.wants.append((asyncio.get_running_loop().time(), yes))
        self.senses.stays(yes)

    def _drop(self) -> None:
        if self._answering:
            self._answering.cancel()

    async def _answer(self, one: Said) -> None:
        for words in self.answer(one):
            await asyncio.sleep(self.THINKS)
            self.say(words, one.number)
        if self.asks:
            self.mouth.ask()

    def say(self, words: str, answers: int | None = None) -> None:
        sentence = self.mind.sign(words)
        try:
            self.mouth.say(sentence, answers)
        except Unsayable:
            self.unsayable.append(words)
        else:
            self.said.append(sentence)

    def got[T](self, kind: type[T]) -> list[T]:
        return [x for _, x in self.news if isinstance(x, kind)]

    @property
    def spoken(self) -> list[tuple[str, Heard]]:
        return [(x.sentence.words, x.heard) for x in self.got(Spoken)]


class Trial:
    def __init__(
        self,
        folder: Path,
        made: dict[str, Made] | None = None,
        legs: HisLegs | None = None,
        **how: Any,
    ) -> None:
        self.loop = asyncio.get_running_loop()
        self.folder = folder
        self.ears, self.voice, self.mind = Ears(), PretendVoice(), PretendMind()
        self.crashes: list[BaseException] = []
        self.slow = dict(SLOW)
        self.breaks_hearing = 0  # so many times more
        self.breaks_seeing = 0
        self.sees: dict[bytes, Glance] = {}
        self.knows: list[bool] = []  # were numbers of the faces wanted, each time?
        self._calls: asyncio.Queue[Connected] = asyncio.Queue()
        self.parts = Parts(
            ears=lambda: _Breakable(self),
            voice=lambda: self.voice,
            shrink=lambda jpeg, to_read: jpeg + (b", large" if to_read else b""),
            apart_ears=self._apart("ears"),
            apart_voice=self._apart("voice"),
            apart_eyes=self._apart("eyes"),
            clock=self.loop.time,
            now=lambda: START + timedelta(seconds=self.loop.time()),
            crashed=self.crashes.append,
            sight=Sight(lambda: self._look, self._apart("sight"), lambda _: LENSES),
        )
        self.senses = HisSenses(
            self.parts,
            folder,
            ["robin-1", "robin-2", "robin-3"],
            LOOKS,
            made or {},
            self.mind.post,
            legs,
            **how,
        )
        self.talker = Talker(self.senses, self.mind)
        self.body = PretendBody(self.ears)
        self.running: list[asyncio.Task[None]] = []

    def _look(self, jpeg: bytes, knows: bool) -> Glance | None:
        """What a test has put in `sees`, by the bytes of the picture."""
        self.knows.append(knows)
        if self.breaks_seeing:
            self.breaks_seeing -= 1
            raise RuntimeError("the seeing crashed")
        return self.sees.get(jpeg)

    def _apart(self, part: str) -> Callable[[Callable[[], Any]], Awaitable[Any]]:
        lock = asyncio.Lock()

        async def one(f: Callable[[], Any]) -> Any:
            async with lock:
                await asyncio.sleep(self.slow[part])
                return f()

        return one

    def connect(self, body: PretendBody) -> None:
        self._calls.put_nowait(body.connected)

    async def begin(self) -> None:
        self.running = [
            asyncio.create_task(self.senses.run(self._calls.get)),
            asyncio.create_task(self.talker.run()),
        ]
        ready = asyncio.create_task(self.senses.ready())
        await self.until(ready.done)
        self.connect(self.body)
        await asyncio.sleep(0.2)

    async def woken(self) -> None:
        self.body.call()
        await asyncio.sleep(0.2)
        assert self.talker.got(Woken)

    async def until(self, what: Callable[[], object], most: float = 30) -> float:
        """How long that took."""
        began = self.loop.time()
        while not what():
            self.alive()
            assert self.loop.time() - began < most, f"it never happened: {self.crashes}"
            await asyncio.sleep(0.01)
        return self.loop.time() - began

    def alive(self) -> None:
        for task in self.running:
            if task.done() and (e := task.exception()):
                raise e

    async def settle(self, seconds: float = 20) -> None:
        await asyncio.sleep(seconds)

    def seconds(self, body: PretendBody | None = None) -> list[tuple[str, float]]:
        """What came out of his speaker."""
        sound = np.frombuffer((body or self.body).speaker.heard, "<i2")
        return [
            (self.voice.sentences[level - 1], len(list(same)) / VOICE_RATE)
            for level, same in groupby(sound.tolist())
        ]

    def heard(self, body: PretendBody | None = None) -> list[str]:
        """Those that were heard whole."""
        return [
            words
            for words, s in self.seconds(body)
            if abs(s - len(words) * LETTER) < 0.001
        ]


class _Breakable(Hearing):
    def __init__(self, t: Trial) -> None:
        super().__init__(t.ears.models, ())
        self._t = t

    def hear(self, piece: Any) -> Any:
        if self._t.breaks_hearing:
            self._t.breaks_hearing -= 1
            raise RuntimeError("the hearing crashed")
        return super().hear(piece)


def trial(
    folder: Path,
    what: Callable[[Trial], Awaitable[None]],
    made: dict[str, Made] | None = None,
    legs: HisLegs | None = None,
    **how: Any,  # for HisSenses
) -> None:
    async def all_of_it() -> None:
        t = Trial(folder, made, legs, **how)
        await t.begin()
        await what(t)
        t.alive()
        for task in t.running:
            task.cancel()

    run(all_of_it())


# ---- anything at all, in any order ----


class _Random(Trial):
    """Whatever may happen to him, at any moment. `wrong` says what never should."""

    SAY = "what is a snail and then".split(), "are they wet".split(), ["robin"], ["um"]

    def __init__(self, folder: Path, seed: int) -> None:
        super().__init__(folder)
        self.r = random.Random(seed)
        self.wrong: list[str] = []
        self.bodies = [self.body, PretendBody(self.ears, "robin-2", 7000)]
        self.gone: list[PretendBody] = []
        self.took = 0
        self.ears.ends = {"then", "wet"}
        r = self.r
        self.talker.THINKS = r.choice((0.0, 0.3, 1.5))

        def answer(_: Said) -> list[str]:
            return [self._sentence() for _ in range(r.randint(0, 5))]

        self.talker.answer = answer

    def _sentence(self) -> str:
        self.took += 1
        return f"Sentence {self.took} of his" + " so" * self.r.randint(0, 12) + "."

    async def live(self) -> None:
        self.connect(self.bodies[1])
        r = self.r
        for body in self.bodies:
            self._watch(body)
        for _ in range(r.randint(8, 30)):
            await asyncio.sleep(r.choice((0.0, 0.05, 0.3, 1.0, 2.5, 6.0)) * r.random())
            await self._something(r.choice(self.bodies))
        self.breaks_hearing, self.voice.breaks = 0, ""
        if r.random() < 0.9:
            await asyncio.sleep(4)
            self.talker.wants_it(False)
        left = 80.0  # s. If nobody says anything he falls asleep by himself in 60
        while left > 0 and (self.senses.awake or left > 75):
            await asyncio.sleep(1)
            left -= 1
        await asyncio.sleep(12)  # longer than he waits for any body
        self.alive()
        self._look_back()

    def _watch(self, body: PretendBody) -> None:
        obey = body.obey

        def watched(m: Any) -> None:
            if isinstance(m, Stay) and body.on and not self._wanted():
                self.wrong.append("a stay outside a conversation")
            obey(m)

        body.obey = watched

    def _wanted(self) -> bool:
        """Did the mind want a conversation at any time in the moment of sending it?"""
        sent = self.loop.time() - LATE
        before = [w for t, w in self.talker.wants if t < sent - 0.001]
        then = [w for t, w in self.talker.wants if abs(t - sent) <= 0.001]
        return any([*before[-1:], *then])

    async def _something(self, body: PretendBody) -> None:
        r, t = self.r, self.talker
        match r.randrange(20):
            case 0 | 1 | 2 | 3:
                body.call()
            case 4 | 5 | 6 | 7 | 8:
                body.hear(" ".join(r.choice(self.SAY)))
                body.pause(r.choice((0.1, 0.8, 1.5)))
            case 9:
                t.mouth.hush()
            case 10:
                t.say(self._sentence())
            case 11:
                t.say(self._sentence(), r.randint(0, 9))
            case 12:
                t.wants_it(r.random() < 0.3)
            case 13:
                self.voice.breaks = r.choice(("", "so so so"))
            case 14:
                self.breaks_hearing = 1
            case 15:
                body.picture(Eye.RIGHT, False, b"video")
                got = await self.senses.still(r.random() < 0.5)
                if isinstance(got, Still) and b"video" in got.jpeg:
                    self.wrong.append("a picture from his video")
            case 16:
                body.answers = r.random() < 0.5
            case 17:
                name = body.connected.name
                body.vanish()
                self.bodies.remove(body)
                again = PretendBody(self.ears, name, body.start + r.random() * 99)
                self._watch(again)
                self.bodies.append(again)
                self.gone.append(body)
                self.connect(again)
            case 18:
                forged = Signed("Something that nobody checked.", b"x")
                try:
                    t.mouth.say(forged)
                    self.wrong.append("he took an unsigned sentence")
                except Unsigned:
                    pass
            case _:
                t.mouth.ask()

    def _look_back(self) -> None:
        signed = {s.words for s in self.talker.said}
        for body in [*self.bodies, *self.gone]:
            for words, _ in self.seconds(body):
                if words not in signed:
                    self.wrong.append(f"unsigned: {words}")
        spoken = self.talker.got(Spoken)
        if [s.sentence for s in spoken] != self.talker.said:
            self.wrong.append("not one Spoken for each sentence, in order")
        self._in_order()
        if self.senses.awake:
            self.wrong.append("he never fell asleep")
        for e in self.crashes:
            if "crashed" not in str(e):
                self.wrong.append(repr(e))

    def _in_order(self) -> None:
        here, number = "", 0  # who was called last, and the newest Said
        late: set[int] = set()  # those whose answers must be over
        for _, x in self.talker.news:
            match x:
                case Woken():
                    if here and here != x.body:
                        self.wrong.append("another was called before that one went")
                    here = x.body
                case Gone():
                    if x.body != here:
                        self.wrong.append("one went that wasn't here")
                    here = ""
                    late.add(number)
                case Said():
                    if x.body != here:
                        self.wrong.append("heard by one that wasn't called")
                    late.add(number)
                    number = x.number
                case Spoken() if x.answers in late and x.heard is not Heard.NOT:
                    self.wrong.append("an older answer was heard after that")
                case _:
                    pass


def random_run(seed: int) -> list[str]:
    async def one(folder: Path) -> list[str]:
        t = _Random(folder, seed)
        await t.begin()
        await t.live()
        for task in t.running:
            task.cancel()
        return t.wrong

    with tempfile.TemporaryDirectory() as folder:
        try:
            wrong = run(one(Path(folder)))
        except Exception as e:
            wrong = [repr(e)]
    return [f"seed {seed}: {x}" for x in wrong]


def random_runs(seeds: Iterable[int]) -> list[str]:
    """Many of them, on every processor, or as many as ROBIN_WORKERS says."""
    workers = int(os.environ.get("ROBIN_WORKERS", 0)) or None
    with ProcessPoolExecutor(workers) as pool:
        return [x for bad in pool.map(random_run, seeds, chunksize=5) for x in bad]


__all__ = ["Loop", "Trial", "random_run", "random_runs", "trial"]
