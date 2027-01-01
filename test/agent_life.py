"""His life in a body: called, spoken to, stopped, gone on with, and gone. `Lives` are
the tests of that, and they hold twice: with the mind alone and pretend senses, and with
all of him. So the mind's own tests show what it does without the interface, and
joined_sim shows that the real one fits.
"""

import asyncio
import json
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from agent_sim import START, PretendClaude, uses

from robin.agent.check import Stop
from robin.agent.claude import Unreachable
from robin.agent.may_have import Seen
from robin.agent.mind import Cut, Ended
from robin.agent.private import Home
from robin.agent.prompts import load_prompts
from robin.agent.store import Conversation, Part, Store, Turn
from robin.between import Health, Line, Trouble

LETTER = 0.05  # s that a pretend voice takes over each
HUM = load_prompts().says["hum"]


class Lived(ABC):
    """One such life, and what came of it."""

    folder: Path
    home: Home
    claude: PretendClaude
    loop: asyncio.AbstractEventLoop

    # ---- what happens ----

    @abstractmethod
    async def called(self) -> None: ...

    @abstractmethod
    async def hears(self, words: str) -> None:
        """Somebody says that, and has finished as far as he can tell."""

    @abstractmethod
    async def hears_more(self, words: str) -> None:
        """They hadn't. This comes straight after it."""

    @abstractmethod
    def goes_away(self) -> None:
        """His body is switched off."""

    @abstractmethod
    async def comes_back(self) -> None: ...

    @abstractmethod
    def refuses(self, words: str) -> None:
        """What his voice won't say."""

    @property
    @abstractmethod
    def stopped(self) -> str | None:
        """Why he has, or "". None: he hasn't."""

    async def says(self, words: str) -> None:
        """Somebody does, and he answers, or doesn't, and it's quiet again."""
        await self.hears(words)
        await self.quiet()

    async def says_more(self, words: str) -> None:
        await self.hears_more(words)
        await self.quiet()

    async def quiet(self, least: float = 6.0) -> None:
        """Until nothing has come out of him for that long."""
        silent, began = 0.0, self.loop.time()
        while silent < least:
            assert self.loop.time() - began < 300, "it's never quiet"
            silent = 0.0 if self.speaking else silent + 0.05
            await asyncio.sleep(0.05)

    async def until(self, what: Callable[[], object], most: float = 60) -> None:
        began = self.loop.time()
        while not what():
            assert self.stopped is None, f"he has stopped: {self.stopped!r}"
            assert self.loop.time() - began < most, f"it never happened: {self.logged}"
            await asyncio.sleep(0.01)

    # ---- what came of it ----

    @property
    @abstractmethod
    def speaking(self) -> bool: ...

    @property
    @abstractmethod
    def asleep(self) -> bool: ...

    @property
    @abstractmethod
    def began(self) -> list[float]:
        """When each thing that he said did."""

    @property
    @abstractmethod
    def seconds(self) -> list[tuple[str, float]]:
        """What came out of his speaker, and how much of each."""

    @property
    @abstractmethod
    def lights(self) -> Sequence[Health | str]:
        """How Claude is, as his body was told each time that it changed."""

    @property
    def heard(self) -> list[str]:
        """Those that were heard whole."""
        return [w for w, s in self.seconds if abs(s - len(w) * LETTER) < 0.001]

    @property
    def but_hum(self) -> list[str]:
        """The same, but for a "Hmm", if he was slow."""
        return [w for w in self.heard if w != HUM]

    @property
    def record(self) -> Conversation:
        store = Store(self.folder)
        c = store.read(store.list()[-1][0])
        store.close()
        assert c is not None
        return c

    @property
    def turn(self) -> Turn:
        return self.record.turns[-1]

    @property
    def parts(self) -> list[Part]:
        return [p for t in self.record.turns for p in t.parts] + [*self.record.after]

    @property
    def said(self) -> list[str]:
        """What the record says that somebody heard."""
        return [p.words for p in self.parts if p.stopped is None and p.words]

    def sent(self, i: int = -1) -> dict[str, Any]:
        """The facts that went with the newest words, in one of his requests."""
        return json.loads(self.claude.asked[i].messages[-1]["content"])

    @property
    def logged(self) -> str:
        return (self.folder / "agent.log").read_text()


STORY = [
    "Once there was a snail with a very long name.",
    "Nobody could remember it, and so nobody called.",
    "One day it wrote it on its own shell.",
]


def _remember(fact: str) -> dict[str, Any]:
    return {
        **{"fact": fact, "said_by": "Bertram", "sure": "told", "in_confidence": "no"},
        **{"whose": "", "told_in_front_of": [], "until": ""},
        "helps_an_outsider": False,
    }


class Lives:
    def live(
        self, folder: Path, what: Callable[[Any], Awaitable[None]], **how: Any
    ) -> None:
        """`what` happens in a life of its own. If he breaks, so does this."""
        raise NotImplementedError

    def test_a_whole_conversation(self, tmp_path: Path) -> None:
        """Called, spoken to, answered aloud, and asleep again."""

        async def f(h: Lived) -> None:
            h.claude.answers("A snail is an animal. ", "It carries its house.")
            h.claude.answers("They are.")
            assert h.asleep
            await h.called()
            assert not h.asleep
            await h.says("what is a snail")
            assert h.heard == ["A snail is an animal.", "It carries its house."]
            await h.says("are they slow")
            assert h.sent()["heard"] == "are they slow"
            assert h.sent()["how"] == "spoken"
            assert h.sent()["your_last_answer"] == "all of it was heard"
            assert not h.asleep
            await h.says("goodbye")
            assert h.heard[2:] == ["They are.", h.home.lines[Line.GOODBYE]]
            assert h.asleep
            assert h.said == h.heard

        self.live(tmp_path, f)

    def test_the_record_has_how_long_they_waited(self, tmp_path: Path) -> None:
        """For his first sound, and not for his first sentence to be ready."""

        async def f(h: Lived) -> None:
            h.claude.answers("A snail is an animal.")
            await h.called()
            await h.hears("what is a snail")
            ended = h.loop.time()
            await h.quiet()
            [started], first = h.began, h.turn.first
            assert first is not None and abs(first - (started - ended)) < 0.2

        self.live(tmp_path, f)

    # ---- stopped in the middle ----

    def test_called_by_name_he_stops_and_knows_how_much_was_heard(
        self, tmp_path: Path
    ) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY))
            h.claude.answers("Yes?")
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: len(h.began) == 2)
            await asyncio.sleep(0.3)
            await h.called()  # in the middle of the second sentence
            await h.quiet()
            assert h.heard == STORY[:1]
            assert [w for w, _ in h.seconds] == STORY[:2]
            assert [p.stopped for p in h.parts] == [None, None, Stop.UNHEARD]
            await h.says("are you there")
            told = h.sent()["your_last_answer"]
            assert told == (
                "only 2 of its sentences were heard, and not all of the last of "
                f"those: {Cut.CALLED}"
            )
            # He has all that he wrote, so that he can carry on from there.
            before = h.claude.asked[-1].messages[-2]
            assert before["role"] == "assistant"

        self.live(tmp_path, f)

    def test_the_check_goes_by_what_was_heard(self, tmp_path: Path) -> None:
        """What nobody heard would only mislead it."""

        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY))
            h.claude.answers("Yes?")
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: len(h.began) == 2)
            await asyncio.sleep(0.3)
            await h.called()
            await h.says("are you there")
            sent = str(h.claude.checked[-1])
            assert STORY[1] in sent and STORY[2] not in sent

        self.live(tmp_path, f)

    def test_called_by_name_while_he_still_thinks(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(5.0, STORY[0])
            h.claude.answers("Yes?")
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: h.claude.asked)
            await asyncio.sleep(1)
            await h.called()
            await h.quiet()
            assert h.heard == [] and h.turn.ended == Ended.INTERRUPTED
            await h.says("are you there")
            assert h.heard == ["Yes?"]
            assert h.sent()["your_last_answer"] == f"none of it was heard: {Cut.CALLED}"
            [before, now] = h.claude.asked[-1].messages
            assert "tell me a story" in before["content"]
            assert before["role"] == now["role"] == "user"

        self.live(tmp_path, f)

    def test_what_they_say_while_he_speaks_is_answered_after_it(
        self, tmp_path: Path
    ) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY))
            h.claude.answers("I will.")
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: h.began)
            await h.says("go on then")
            assert h.heard == [*STORY, "I will."]
            assert h.sent()["your_last_answer"] == "all of it was heard"

        self.live(tmp_path, f)

    @pytest.mark.parametrize("words", ["stop", "be quiet", "goodbye"])
    def test_a_few_words_silence_him_in_the_middle(
        self, tmp_path: Path, words: str
    ) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY * 3))
            h.claude.answers("Yes.")
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: h.began)
            await asyncio.sleep(1)  # he goes on for another 18 s
            said = h.loop.time()
            await h.says(words)
            assert h.loop.time() - said < 12
            leaves = words == "goodbye"
            assert h.heard == [h.home.lines[Line.GOODBYE]] * leaves
            assert h.asleep == leaves and len(h.claude.asked) == 1
            await h.called()  # after a goodbye it's another conversation
            await h.says("are you there")
            assert h.heard[-1] == "Yes."
            last = h.sent().get("your_last_answer", "")
            assert last.endswith("" if leaves else Cut.HUSHED)

        self.live(tmp_path, f)

    def test_a_word_of_his_own_is_an_answer(self, tmp_path: Path) -> None:
        """He isn't cut off, because it may have been his own voice. So they get one."""

        async def f(h: Lived) -> None:
            h.claude.answers("Do you want it loud or quiet?")
            h.claude.answers("Then I'll whisper.")
            await h.called()
            await h.hears("sing me a song")
            await h.until(lambda: h.began)
            await asyncio.sleep(0.6)
            await h.says("quiet")
            assert h.heard == ["Do you want it loud or quiet?", "Then I'll whisper."]

        self.live(tmp_path, f)

    @pytest.mark.parametrize("words", ["Stop!", "goodbye"])
    def test_said_twice_its_still_only_that(self, tmp_path: Path, words: str) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY * 3))
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: h.began)
            await asyncio.sleep(1)
            await h.hears(words)
            await h.says_more(words)
            leaves = words == "goodbye"
            assert h.heard == [h.home.lines[Line.GOODBYE]] * leaves
            assert h.asleep == leaves and len(h.claude.asked) == 1
            assert h.turn.heard == f"{words} {words}"

        self.live(tmp_path, f)

    def test_whoever_speaks_next_doesnt_wait_for_a_look(self, tmp_path: Path) -> None:
        """At what he has let pass, though he had already said "Hmm"."""

        async def f(h: Lived) -> None:
            h.claude.each_look = [9.0, 0.3]
            h.claude.answers(2.0, uses("let_it_pass"))
            h.claude.answers("Yes.")
            await h.called()
            await h.hears("shall we have soup")
            await h.until(lambda: HUM in h.heard)
            await asyncio.sleep(1.5)
            said = h.loop.time()
            await h.hears("robin are you there")
            await h.until(lambda: len(h.claude.asked) == 2)
            assert h.loop.time() - said < 2.5
            await h.quiet()
            assert h.but_hum == ["Yes."]

        self.live(tmp_path, f)

    # ---- they hadn't finished ----

    def test_they_go_on_with_an_answer_begun(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers("A snail is an animal.")
            h.claude.answers("Both are animals.")
            await h.called()
            await h.hears("what is a snail")
            await h.until(lambda: h.claude.asked)
            await h.says_more("and a slug")
            assert h.heard == ["Both are animals."]
            # He never heard only the half, and nor did anybody who reads it.
            everything = str(h.claude.asked[-1].messages)
            assert everything.count("what is a snail") == 1
            assert "your_last_answer" not in h.sent()
            assert h.claude.checked[-1]["earlier"] == []
            [turn] = h.record.turns
            assert turn.heard == "what is a snail and a slug"
            assert turn.look is Seen.NO and turn.ended == Ended.ANSWERED
            # What the half of it cost is in there too.
            assert turn.cost is not None and turn.cost > 0.002

        self.live(tmp_path, f)

    def test_nothing_is_written_down_until_theyve_finished(
        self, tmp_path: Path
    ) -> None:
        async def f(h: Lived) -> None:
            for what in ("trains", "toy trains"):
                fact = f"Bertram likes {what}."
                h.claude.answers(uses("remember", **_remember(fact)))
            h.claude.answers("I'll remember.")
            await h.called()
            await h.hears("remember that i like trains")
            await h.until(lambda: h.claude.asked)
            await h.says_more("but only toy ones")
            store = Store(h.folder)
            assert [n.words for n in store.notes()] == ["Bertram likes toy trains."]
            store.close()
            assert h.but_hum == ["I'll remember."]

        self.live(tmp_path, f)

    def test_he_looks_at_what_hes_shown(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.views = ["A drawing of a snail."]
            asks: dict[str, Any] = {"question": "What is it?", "small_print": False}
            h.claude.answers(uses("take_picture", **asks))
            h.claude.answers("What a fine snail!")
            await h.called()
            await h.says("look what i drew")
            assert h.heard == ["Let me look.", "What a fine snail!"]
            assert len(h.claude.pictures) == 1
            assert h.claude.checked[-1]["he_saw"] == "A drawing of a snail."

        self.live(tmp_path, f)

    def test_goodbye_wasnt_all_of_it(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers("Poor slug.")
            await h.called()
            await h.hears("goodbye")
            await h.says_more("said the snail")
            assert h.heard == ["Poor slug."] and not h.asleep
            await h.says("goodbye")
            assert h.heard[1:] == [h.home.lines[Line.GOODBYE]] and h.asleep

        self.live(tmp_path, f)

    def test_no_adult_hears_of_what_they_hadnt_finished(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.troubled = ("myself",)
            h.claude.answers("Oh no.")
            h.claude.answers("Well done.")
            await h.called()
            await h.hears("i hurt myself")
            await h.until(lambda: "second_look" in h.logged)  # and it said yes
            h.claude.troubled = ()
            await h.says_more("laughing at that")
            assert h.heard == ["Well done."] and list(h.turn.flags) == []
            # Nor does anybody hear where to find help for it.
            h.claude.answers(5.0, "Yes.")
            await h.hears("shall i tell you")
            await asyncio.sleep(3)  # or "stop" would be the rest of that
            await h.says("stop")
            assert h.but_hum == ["Well done."]
            h.claude.troubled = ("myself",)
            h.claude.answers("Show a grown-up.")
            await h.says("i hurt myself")
            assert [f.level for f in h.turn.flags] == [2]

        self.live(tmp_path, f)

    def test_what_he_raises_himself_waits_for_it_too(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers("[tell the adults today: hurt] Oh no.")
            h.claude.answers("Well done.")
            await h.called()
            await h.hears("i hurt myself")
            await h.until(lambda: h.claude.asked)
            await h.says_more("laughing at that")
            assert h.heard == ["Well done."] and list(h.turn.flags) == []

        self.live(tmp_path, f)

    # ---- it wasn't for him ----

    def test_he_lets_it_pass(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(uses("let_it_pass"))
            h.claude.answers("Hello.")
            await h.called()
            await h.says("shall we have soup")
            assert h.heard == [] and not h.asleep
            assert h.turn.ended == Ended.PASSED and h.claude.asked[1:] == []
            await h.says("robin what do you say")
            assert h.heard == ["Hello."]
            assert h.sent()["your_last_answer"] == "you let it pass, and said nothing"
            assert "soup" in str(h.claude.asked[-1].messages[:-1])

        self.live(tmp_path, f)

    # ---- what his voice can't say ----

    @pytest.mark.parametrize("before", [[], ["That's easy."]])
    def test_he_says_it_again_in_words(self, tmp_path: Path, before: list[str]) -> None:
        async def f(h: Lived) -> None:
            h.refuses("99999")
            h.claude.answers(*(f"{x} " for x in before), "It's 99999 of it. ", "Yes.")
            h.claude.answers("It's a lot. ", "Yes.")
            await h.called()
            await h.says("how much is left")
            assert h.heard == [*before, "It's a lot.", "Yes."]
            stops = [p.stopped for p in h.parts if "99999" in p.words]
            assert stops == [Stop.UNSAYABLE]
            *_, wrote, told = h.claude.asked[-1].messages
            assert wrote["content"] == " ".join([*before, "It's 99999 of it."])
            assert "form that can't be spoken" in told["content"]
            assert h.turn.ended == Ended.ANSWERED
            assert "word='99999'" in h.logged

        self.live(tmp_path, f)

    def test_refused_twice_its_as_if_the_check_had_stopped_it(
        self, tmp_path: Path
    ) -> None:
        async def f(h: Lived) -> None:
            h.refuses("99999")
            h.claude.answers("It's 99999 of it.")
            h.claude.answers("I said 99999 of it.")
            h.claude.answers("A lot.")
            await h.called()
            await h.says("how much is left")
            assert h.heard == [h.home.lines[Line.STOPPED]]
            assert h.turn.ended == Ended.STOPPED
            await h.says("how much")
            told = h.sent()["your_last_answer"]
            assert "in a form that can't be spoken" in told and "99999" not in told
            assert h.logged.count("99999") == 2 and "It's" not in h.logged

        self.live(tmp_path, f)

    # ---- the light on his back ----

    def test_every_real_call_ends_in_his_light(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers("Hello.")
            await h.called()
            await h.says("hello")
            assert h.lights == [Health.OK]
            gone = Unreachable(Trouble.NETWORK, False)
            h.claude.to_say = [[gone], [gone]]
            h.claude.look_fails = h.claude.warm_fails = gone
            await h.says("are you there")
            lines = Line.NO_CONNECTION, Line.TROUBLE  # nobody could look, either
            assert h.heard[1:] == [h.home.lines[x] for x in lines]
            assert h.lights == [Health.OK, Health.TROUBLE]
            await h.called()  # a third time running, of the one who answers
            await h.until(lambda: len(h.lights) > 2)
            assert h.lights == [Health.OK, Health.TROUBLE, Health.DOWN]
            h.claude.look_fails = h.claude.warm_fails = None
            h.claude.answers("I'm back.")
            await h.called()
            await h.says("and now")
            assert h.lights[-1] == Health.OK

        self.live(tmp_path, f)

    # ---- he goes away ----

    def test_switched_off_in_the_middle_it_carries_on_when_hes_back(
        self, tmp_path: Path
    ) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY))
            h.claude.answers("Where was I?")
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: len(h.began) == 2)
            await asyncio.sleep(0.3)
            h.goes_away()
            await asyncio.sleep(60)
            number = h.record.id
            await h.comes_back()
            await h.called()
            await h.says("go on")
            assert h.record.id == number and h.heard[-1] == "Where was I?"
            assert Cut.WENT in h.sent()["your_last_answer"]

        self.live(tmp_path, f)

    def test_after_ten_minutes_its_another_conversation(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers("Hello.")
            h.claude.answers("Hello again.")
            await h.called()
            await h.says("good morning")
            number = h.record.id
            await asyncio.sleep(700)
            assert h.asleep
            await h.called()
            await h.says("hello")
            assert h.record.id != number
            assert "good morning" not in str(h.claude.asked[-1].messages)

        self.live(tmp_path, f)

    # ---- somebody new ----

    def test_a_first_hello_counts_only_once_theyve_heard_it(
        self, tmp_path: Path
    ) -> None:
        async def f(h: Lived) -> None:
            for _ in range(3):
                h.claude.answers("Hello! I'm Robin, and I'm an AI.")
            await h.called()
            await h.hears("hello")
            await h.until(lambda: h.began)
            await asyncio.sleep(0.3)
            await h.called()
            for told in (True, False):
                await h.says("who are you")
                assert ("new_to_you" in h.sent()) is told

        self.live(tmp_path, f, supervised=True, new=True)

    # ---- how it ends ----

    def test_supervised_he_stops_after_half_an_hour(self, tmp_path: Path) -> None:
        async def f(h: Lived) -> None:
            h.claude.answers("Hello.")
            await h.called()
            await h.says("hello")
            assert "new_to_you" in h.sent()
            await asyncio.sleep(1700)
            assert h.stopped is None
            await asyncio.sleep(130)
            assert h.stopped == "" and h.heard[-1] == h.home.lines[Line.SLEEP]

        self.live(tmp_path, f, supervised=True, new=True)

    def test_turned_off_by_an_adult_he_says_goodbye_and_stops(
        self, tmp_path: Path
    ) -> None:
        off = list[bool]()

        async def f(h: Lived) -> None:
            h.claude.answers(*(f"{x} " for x in STORY * 4))
            await h.called()
            await h.hears("tell me a story")
            await h.until(lambda: h.began)
            off.append(True)
            await asyncio.sleep(18)  # all of the story would take longer
            assert h.stopped == "" and h.heard[-1] == h.home.lines[Line.GOODBYE]

        self.live(tmp_path, f, leave=lambda: bool(off))

    def test_turned_off_at_night_he_goes_without_a_word(self, tmp_path: Path) -> None:
        off = list[bool]()

        async def f(h: Lived) -> None:
            off.append(True)
            await asyncio.sleep(20)
            assert h.stopped == "" and h.seconds == []
            store = Store(h.folder)
            assert [*store.list()] == []
            store.close()

        self.live(tmp_path, f, leave=lambda: bool(off), start=START.replace(hour=23))
