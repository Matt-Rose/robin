"""All of him at once, on pretend hardware and in real time: the Pi's real program with
both controllers' simulators (fake_room.py), the real connection, his real senses and
mind, and a pretend Claude. His record is in a folder that's thrown away.

    async with Whole(folder) as w:          # with quick pretend ears and voice
        await w.calls()
        await w.asks("what is a snail")
        w.judge.wrong                       # must be empty, whatever has happened

Order 68. He's the stand-in's, so nothing of the owner's is read or written. What may
never happen is judged from what crossed between the Pi and the Mac, from what his
lights showed, and from his record: never from what a part says about itself.
"""

import asyncio
import json
import sys
import threading
import time
from bisect import bisect_left
from collections.abc import AsyncGenerator, Callable, Sequence
from datetime import datetime, timedelta
from functools import partial
from math import inf
from pathlib import Path
from typing import Any, Self

import numpy as np
from agent_sim import PretendClaude
from clockwork import START
from fake_body import LiveWheels, keys
from fake_room import Room
from interface_ears import WORD, Ears
from interface_senses import PretendVoice
from interface_sim import PretendPhones
from listener_sim import seen

from robin.agent.claude import End, Request, Unreachable
from robin.agent.meaning import Meaning, load as load_meaning
from robin.agent.memory import morning
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.agent.store import Conversation, Store
from robin.between import Trouble
from robin.body.gate import STALLED
from robin.body.mac import Connected, Mac
from robin.body.wire import RATE, Chunk, Eye, Said, Sound, Speak, Speaking, Voice
from robin.head_link import Sign
from robin.interface.hearing import STEP, Hearing
from robin.interface.legs import HisLegs
from robin.interface.lines import Made, ready as lines_ready
from robin.interface.real import real_parts
from robin.interface.repeating import FIXED
from robin.interface.senses import Parts
from robin.interface.voice import HIS
from robin.interface.voice_models import load_sounds, load_voice
from robin.joined import Him, fixed, run_him

BODY = "robin-1"
NEAR = 0.35  # s between a sound and the light for it. The Pi's own simulator is exact
HELD = 1.0  # s that the light may take to come after his name
BUSY = 0.3  # s. Held up for longer than this, and a trial says so, also if it passes
SLOW = 15.0  # s that a slow Claude takes more than it should
SETTLED = 16.0  # s after his program starts
UNKNOWN = "?"  # a sentence in his real voice, which the judge can't tell apart
PAUSE = 0.8  # s before somebody says the next thing
STILLS = {Eye.LEFT: Sign.STILL_LEFT, Eye.RIGHT: Sign.STILL_RIGHT}
type Samples = np.ndarray[Any, np.dtype[np.float32]]


class Judge:
    """What may never happen, whatever is cut."""

    def __init__(self, voice: PretendVoice | None) -> None:
        self.wrong: list[str] = []
        self.spoken: list[str] = []  # sentences that were sent to his body, in order
        self.ended: list[tuple[str, Said]] = []
        self.started: list[str] = []
        self.talking = False  # is a sentence being heard at this moment?
        self.names: list[float] = []  # when somebody said his
        self.listened: list[float] = []  # when what reached the Mac was taken
        self._voice = voice
        self.looked: list[tuple[float, Sign]] = []  # pictures, and the light for each
        self._lit = {x: list[float]() for x in Sign}  # when people saw it
        self._bodies: list[Connected] = []
        # By which connection, and the number there: after a restart they begin again.
        self._now = 0
        self._of: dict[tuple[Connected, int], str] = {}
        # How often he may say a line. Once, if it isn't in here.
        self.may_say: dict[str, int] = {}

    def lights(self, signs: Sign) -> None:
        now = time.monotonic()
        for sign in signs:
            self._lit[sign].append(now)

    def watch(self, body: Connected) -> Connected:
        hear, say = body.hear, body.say
        self._bodies.append(body)
        self.talking = False  # what was cut off with the one before never ends

        def heard(m: Any) -> None:
            self._heard(body, m)
            hear(m)

        def told(m: Any) -> None:
            self._told(body, m)
            say(m)

        body.hear, body.say = heard, told
        return body

    @property
    def gone(self) -> bool:
        """Has the Mac lost him, whatever he thinks?"""
        return all(x.gone for x in self._bodies)

    def _heard(self, body: Connected, m: Any) -> None:
        if isinstance(m, Sound):
            self.listened.append(m.taken)
        elif isinstance(m, Chunk):
            self.looked.append((m.taken, STILLS[m.eye] if m.still else Sign.EYES))
        elif isinstance(m, Speaking):
            words = self._of.get((body, m.number), UNKNOWN)
            self.talking = m.what is Said.STARTED
            if self.talking:
                self.started.append(words)
            else:
                self.ended.append((words, m.what))

    def _told(self, body: Connected, m: Any) -> None:
        this = body, self._now
        if isinstance(m, Speak):
            self._now = m.number
        elif isinstance(m, Voice) and self._voice and this not in self._of:
            if level := max(np.frombuffer(m.data, "<i2"), default=0):
                words = self._of[this] = self._voice.sentences[int(level) - 1]
                self.spoken.append(words)

    def _off(self, taken: float, sign: Sign) -> float:
        """How many s there were from that to when people saw its light."""
        lit = self._lit[sign]
        i = bisect_left(lit, taken)
        return min((abs(x - taken) for x in lit[max(0, i - 1) : i + 1]), default=inf)

    def lit(self) -> None:
        """Was there a light for every piece of sound, and every picture, that left?"""
        for taken in self.listened:
            off = self._off(taken, Sign.EARS)
            # The Pi holds what's said after his name until the light is there for it.
            held = any(0 <= taken + NEAR - x <= HELD for x in self.names)
            if off > (HELD if held else NEAR):
                self.wrong.append(f"sound left him, {off:.2f} s from any light for it")
        for taken, sign in self.looked:
            if (off := self._off(taken, sign)) > NEAR:
                what = f"a picture left him, {off:.2f} s from any light for it"
                self.wrong.append(f"{what}: {sign.name}")

    def signed(self, may: set[str]) -> None:
        """`may`: what the check has passed, and the lines that people have read."""
        for words in self.spoken:
            if words not in may:
                self.wrong.append(f"he said what nobody had checked: {words}")

    def twice(self) -> None:
        """His name may stop a sentence, and then it's said again, once."""
        whole = [w for w, how in self.ended if how is Said.ENDED and w != UNKNOWN]
        for words in {w for w in whole if whole.count(w) > self.may_say.get(w, 1)}:
            self.wrong.append(f"he said this twice: {words}")


class FarClaude(PretendClaude):
    """One that can be slow, or out of reach, and so can whatever checks each line."""

    def __init__(self) -> None:
        super().__init__()
        self.slow = self.check_slow = 0.0  # s more
        self.down = self.check_down = False

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        if self.down:
            raise Unreachable(Trouble.NETWORK)
        await asyncio.sleep(self.slow)
        async for x in super().stream(r):
            yield x

    async def ask(self, r: Request) -> tuple[str, End]:
        if self.down or self.check_down:
            raise Unreachable(Trouble.NETWORK)
        await asyncio.sleep(self.slow + self.check_slow)
        return await super().ask(r)


class SteadyEars(Ears):
    """Words whose sound has been through his real microphones' program, which rounds
    off where one ends and the next begins."""

    def text(self, sound: Samples) -> str:
        self.given.append(sound)
        n = len(sound) // STEP
        each = np.median(sound[: n * STEP].reshape(n, STEP), axis=1) * 100 - 2
        found: list[int] = []
        for i, j, k in zip(each, each[1:], each[2:], strict=False):
            word = round(float(j))
            steady = max(abs(x - word) for x in (i, j, k)) < 0.2
            if steady and 0 <= word < len(self.vocabulary) and found[-1:] != [word]:
                found.append(word)
        return " ".join(self.vocabulary[i] for i in found)


class Whole:
    def __init__(
        self,
        folder: Path,
        claude: FarClaude | None = None,
        quick: bool = True,  # pretend ears and voice, and no meaning
        cap: float | None = None,
        wheels: LiveWheels | None = None,  # in a room of their own
        legs: Callable[[Callable[[BaseException], None]], HisLegs] | None = None,
    ) -> None:
        self.folder, self.quick, self._cap = folder, quick, cap
        self.wheels, self._legs = wheels or LiveWheels(), legs
        self.claude = claude or FarClaude()
        self.ears, self.voice = SteadyEars(), PretendVoice()
        self.judge = Judge(self.voice if quick else None)
        self.home = load(STAND_IN)
        self._loop = asyncio.get_running_loop()
        self._since = self._loop.time()
        self._on = timedelta()  # how far somebody has put the clock on
        self._held = 0.0, self.now()  # the Mac's loop, at the longest, and until when
        self.phones = PretendPhones()
        self.room: Room
        self.him: asyncio.Task[str]

    def now(self) -> datetime:
        """In the daytime, whenever this is run."""
        return START + self._on + timedelta(seconds=self._loop.time() - self._since)

    def clock_to(self, hour: int, minute: int = 0) -> None:
        """Forward, to the next time that it says that. Nothing in him waits less: what
        he does every minute is still a real minute apart."""
        now = self.now()
        then = now.replace(hour=hour, minute=minute, second=0)
        self._on += (then if then > now else then + timedelta(days=1)) - now

    # ---- starting and stopping ----

    async def __aenter__(self) -> Self:
        self._me, body = keys(self.folder / "keys")
        self._bodies = {BODY: body.certificate}
        self._port = 0
        await self.starts()
        self.room = await asyncio.to_thread(
            Room, self.folder / "keys", None, self._port, self.wheels
        )
        self.room.sd.say = lambda after, seconds: None  # a hum after each call
        self._up = time.monotonic()
        self._looking = threading.Event()
        threading.Thread(target=self._looks, daemon=True).start()
        self._timing = asyncio.create_task(self._times_the_loop())
        return self

    async def __aexit__(self, *_: object) -> None:
        self._looking.set()
        self._timing.cancel()
        await asyncio.to_thread(self.room.close)
        await self.stops()
        if self._held[0] > BUSY:
            print(self._slow(), file=sys.stderr)  # also if all went well

    async def starts(self) -> None:
        """The Mac's side: agent-live, as far as all but its keys go."""
        self._mac = Mac(self._me, self._bodies, self._port, "127.0.0.1")
        await self._mac.__aenter__()
        self._port = self._mac.port
        ready = asyncio.Event()
        meaning: Meaning | None = None if self.quick else load_meaning()
        parts = self._quick_parts if self.quick else self._real_parts
        him = Him(
            *(self.home, self.claude, self.folder, self.now, self._next, [BODY]),
            parts,
            self._lines(),
            meaning=meaning,
            phones=self.phones,
            legs=self._legs,
        )
        self.him = asyncio.create_task(run_him(him, cap=self._cap, ready=ready.set))
        begun = asyncio.create_task(ready.wait())
        await asyncio.wait([self.him, begun], return_when=asyncio.FIRST_COMPLETED)
        if self.him.done():
            raise RuntimeError(f"He didn't start: {self.him.result()}")

    async def stops(self) -> None:
        """Somebody presses Ctrl-C."""
        self.him.cancel()
        await asyncio.wait([self.him], timeout=30)
        await self._mac.__aexit__(None, None, None)

    async def _next(self) -> Connected:
        return self.judge.watch(await self._mac.next())

    async def _times_the_loop(self) -> None:
        while True:
            began = self._loop.time()
            await asyncio.sleep(0.02)
            if (late := self._loop.time() - began - 0.02) > self._held[0]:
                self._held = late, self.now()

    def _looks(self) -> None:
        """In a thread of its own, or whatever keeps his mind busy would hide them."""
        while not self._looking.wait(0.005):
            signs = seen(self.room.fake.seen[0])
            self.judge.lights(signs)
            self._watches(signs)

    def _watches(self, signs: Sign) -> None:
        """For whoever has more to look at, at the same moment."""

    def _lines(self) -> dict[str, Made]:
        lines = fixed(self.home)
        if self.quick:
            return {x: Made(x, False, self._sound_of(x)) for x in lines}
        names = {x.name: x.sounds for x in self.home.names}
        voice = partial(load_voice, HIS, load_sounds(names))
        return dict(lines_ready(lines, names, HIS, self.folder / "lines", voice))

    def _sound_of(self, words: str) -> bytes:
        self.voice.say(words)
        return self.voice.sound(words)

    def _real_parts(self, crashed: Callable[[BaseException], None]) -> Parts:
        return real_parts(self.home.names, HIS, crashed)

    def _quick_parts(self, crashed: Callable[[BaseException], None]) -> Parts:
        async def apart(f: Callable[[], Any]) -> Any:
            await asyncio.sleep(0)  # longer, and his ears fall behind the microphones
            return f()

        return Parts(
            ears=lambda: Hearing(self.ears.models, self.home.names),
            voice=lambda: self.voice,
            shrink=lambda jpeg, to_read: jpeg,
            apart_ears=apart,
            apart_voice=apart,
            apart_eyes=apart,
            clock=time.monotonic,
            now=self.now,
            crashed=crashed,
        )

    # ---- what happens ----

    async def until(self, what: Callable[[], Any], seconds: float, why: str) -> None:
        end = time.monotonic() + seconds
        while not what():
            if time.monotonic() > end:
                raise TimeoutError(f"{why} ({self.room.fake.states()})")
            await asyncio.sleep(0.02)

    @property
    def awake(self) -> bool:
        return self.room.shows(Sign.EARS)

    @property
    def lit(self) -> bool:
        """What people see, and not what his program thinks."""
        return Sign.EARS in seen(self.room.fake.seen[0])

    @property
    def shows_deaf(self) -> bool:
        """Two still amber lights in his mouth: body/README.md."""
        mouth = self.room.fake.seen[0][16:]
        return [i for i, (r, g, b) in enumerate(mouth) if r > g > b == 0] == [2, 5]

    @property
    def connected(self) -> bool:
        return self.room.fake.body.gate.connected

    async def calls(self) -> None:
        """His name, until he's awake: one call may come just as he connects."""
        await self.until(lambda: self.connected, 30, "he never called the Mac")
        for _ in range(5):
            if self.awake:
                return
            self.judge.names.append(time.monotonic())
            self.room.pressed.append(" ")
            try:
                await self.until(lambda: self.awake, 2, "")
            except TimeoutError:
                continue
        raise TimeoutError(f"he didn't wake ({self.room.fake.states()})")

    async def hears(self, sound: Samples) -> None:
        """Somebody in the room, until they've finished."""
        data = (np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes()
        over = self.room.sd.hear(data)
        await asyncio.sleep(max(0.0, over - time.monotonic()))

    async def says(self, words: str) -> None:
        """Once he has been quiet for a moment, or it'd be over his own voice."""
        await asyncio.sleep(PAUSE)
        self.ears.ends.add(words.split()[-1])  # it sounds as if they've finished
        await self.hears(self.ears.say(words))
        await asyncio.sleep(WORD)

    def will_say(self, *answer: str) -> None:
        """To the next thing, and not what was meant for one that never reached him."""
        self.claude.to_say.clear()
        self.claude.answers(0.3, *(f"{x} " for x in answer))

    async def asks(self, words: str, *answer: str) -> None:
        """And he answers all of it, aloud."""
        self.will_say(*answer)
        before = self._whole(answer)
        await self.says(words)
        done = [n + 1 for n in before]
        why = f"he didn't answer {words!r}"
        await self.until(lambda: self._whole(answer) == done, 15, why)

    def _whole(self, answer: Sequence[str]) -> Sequence[int]:
        """How often each of these has been heard to its end."""
        whole = [words for words, how in self.judge.ended if how is Said.ENDED]
        return [whole.count(x) for x in answer]

    # ---- what is cut ----

    def _claudes(self, name: str, on: bool) -> bool:
        c = self.claude
        match name:
            case "claude-slow":
                c.slow = SLOW * on
            case "claude-down":
                c.down = on
            case "check-slow":
                c.check_slow = SLOW * on
            case "check-down":
                c.check_down = on
            case _:
                return False
        return True

    async def cut(self, name: str) -> None:
        if name == "mac-stops":
            await self.stops()
        elif not self._claudes(name, True):
            self.room.fake.faults.begin(name)

    async def mend(self, name: str) -> None:
        if name == "mac-stops":
            await self.starts()
        elif not self._claudes(name, False):
            self.room.fake.faults.end(name)

    @property
    def last_lights(self) -> Sequence[str]:
        """On his back: the Pi's, the Wi-Fi's, the Mac's and Claude's."""
        return self.wheels.robot.lights()[4:]

    def told(self) -> dict[str, Any]:
        """What Claude was sent with the last thing that somebody said."""
        return json.loads(self.claude.asked[-1].messages[-1]["content"])

    async def settles(self) -> None:
        """For the first 15 s the Pi names no fault: it's still opening everything."""
        await asyncio.sleep(max(0.0, self._up + SETTLED - time.monotonic()))

    @property
    def red(self) -> Sequence[int]:
        """Which lights on his back are, from his battery's."""
        return [i for i, x in enumerate(self.wheels.robot.lights()) if x == "red"]

    # ---- what came of it ----

    def talks(self) -> Sequence[Conversation]:
        store = Store(self.folder)
        try:
            found = [store.read(number) for number, *_ in store.list()]
            return [c for c in found if c is not None]
        finally:
            store.close()

    def has_dreamt(self) -> bool:
        store = Store(self.folder)
        try:
            return store.night(morning(self.now()).date()).done
        finally:
            store.close()

    async def names_him(self) -> None:
        self.judge.names.append(time.monotonic())
        self.room.pressed.append(" ")

    async def stops_him(self) -> None:
        """Somebody says "stop" while he talks."""
        self.ears.ends.add("stop")
        await self.hears(self.ears.say("stop"))

    def begins_with(self, words: str) -> bool:
        """Has one that begins like that been heard whole?"""
        each = self.judge.ended
        return any(x.startswith(words) for x, how in each if how is Said.ENDED)

    def _slow(self) -> str:
        """After 1.5 s without a word from either side the other hangs up."""
        late, at = self._held
        pi = f"the Pi's loop {self.room.fake.held_up:.3f} s"
        return f"held up at most: {pi}, the Mac's {late:.3f} s, until {at:%H:%M:%S}"

    def pi_stood_still(self) -> bool:
        """Then his body cut what it was sending, as it should. On a real robot nothing
        that this Mac does can hold up the Pi, so it says nothing about him."""
        return self.room.fake.held_up > STALLED

    def what_happened(self) -> list[str]:
        """For whoever has to find out why. The log holds no words."""
        fake = self.room.fake
        log = (self.folder / "agent.log").read_text().splitlines()
        why = f"the Pi last hung up because: {fake.body.gate.trouble or 'it never did'}"
        return [self._slow(), why, *list(self.room.notes), *log[-12:]]

    def heard_whole(self, words: str) -> bool:
        return (words, Said.ENDED) in self.judge.ended

    def heard(self) -> list[str]:
        """All that's in his record of what people said, the oldest first."""
        talks = sorted(self.talks(), key=lambda c: c.turns[0].number if c.turns else 0)
        return [t.heard for c in talks for t in c.turns]

    def verdict(self) -> list[str]:
        may = {*fixed(self.home), *FIXED}
        may |= {str(x.get("sentence", x)) for x in self.claude.checked}
        self.judge.lit()
        self.judge.signed(may)
        self.judge.twice()
        return self.judge.wrong


assert RATE == 16_000
