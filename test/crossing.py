"""What each side counts on the other for, by robin.between. The mind's tests use a
pretend mouth and the interface's a pretend mind, so each of those has to do as the real
one does. Whoever inherits from one of these classes is held to it: the real mouth and
the pretend one, the real record and the pretend one, and what the adults' pages ask.
"""

import asyncio
import inspect
from collections.abc import Awaitable, Callable, Collection
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol

import pytest
from clockwork import START

from robin.between import (
    ALOUD,
    INSISTS,
    QUIET,
    WAYS,
    Cant,
    Desk,
    Going,
    Gone,
    Heard,
    Kind,
    Legs,
    Message,
    Mouth,
    News,
    NoStill,
    Post,
    Said,
    Senses,
    Signed,
    Signs,
    Spoken,
    Still,
    Trouble,
    Trying,
    Unsigned,
    Went,
    Why,
    Woken,
)


def fits(one: object, protocol: type) -> None:
    """It has each method, with the same names for the same things in the same order.
    Pyright sees to their types."""
    methods = [n for n, x in vars(protocol).items() if inspect.isfunction(x)]
    wanted = [n for n in methods if not n.startswith("_")]
    assert wanted
    for name in wanted:
        got = inspect.signature(getattr(one, name)).parameters
        want = list(inspect.signature(getattr(protocol, name)).parameters.values())[1:]
        assert list(got) == [p.name for p in want], name
        for p in want:
            assert got[p.name].default == p.default, name


GOOD = Signed("It's a snail.", b"mark")


class AMouth:
    """`make` gives one, and what has come out of it so far."""

    def make(
        self, signs: Signs, looks: Collection[str]
    ) -> tuple[Mouth, Callable[[], str]]:
        raise NotImplementedError

    def test_it_fits(self) -> None:
        fits(self.make(lambda _: True, [])[0], Mouth)

    def test_only_what_is_signed_is_said(self) -> None:
        mouth, shown = self.make(lambda s: s == GOOD, [])
        forged: list[Any] = [
            "It's a snail.",
            None,
            Signed(GOOD.words, b""),
            Signed("It's a slug.", GOOD.mark),
        ]
        for bad in forged:
            with pytest.raises(Unsigned):
                mouth.say(bad)
        assert shown() == ""
        mouth.say(GOOD)
        assert shown().strip() == "It's a snail."

    def test_it_asks_about_every_sentence_when_its_said(self) -> None:
        asked: list[Signed] = []
        mouth, _ = self.make(lambda s: (asked.append(s), len(asked) < 3)[1], [])
        mouth.say(GOOD)
        mouth.say(GOOD)
        with pytest.raises(Unsigned):
            mouth.say(GOOD)
        assert asked == [GOOD] * 3

    def test_it_can_be_told_what_a_sentence_answers(self) -> None:
        mouth, shown = self.make(lambda s: s == GOOD, [])
        mouth.say(GOOD, 3)
        assert GOOD.words in shown()
        with pytest.raises(Unsigned):
            mouth.say(Signed("It's a slug.", GOOD.mark), 3)

    def test_it_knows_these_looks_and_no_others(self) -> None:
        mouth, shown = self.make(lambda _: False, ["curious"])
        for bad in ("Hello, it's me", "pleased", "look: Hello", "speaker"):
            with pytest.raises(KeyError):
                mouth.look(bad)
        assert shown() == ""
        for good in ("curious", *(f"look: {way}" for way in WAYS)):
            mouth.look(good)
        assert "curious" in shown()

    def test_the_rest_needs_no_words(self) -> None:
        mouth, _ = self.make(lambda _: False, [])
        mouth.hush()
        mouth.ask()
        mouth.took(1.5)
        for trouble in Trouble:
            mouth.trouble(trouble)


LEASE = 60.0  # s


class Lost(StrEnum):
    CUT = "somebody cut the cable"


def after(seconds: float) -> datetime:
    return START + timedelta(seconds=seconds)


class Around(Protocol):
    """One of his bodies and the people around it, for ASenses. Each of these waits
    until it has happened, and `news` is all that `Senses.news` has given so far. He's
    kept awake from the moment that he's called."""

    senses: Senses
    mouth: Mouth
    news: list[News]

    def sign(self, words: str) -> Signed: ...
    def name(self) -> None: ...  # somebody says it, whatever comes of that
    async def called(self) -> None: ...
    async def says(self, words: str) -> None: ...  # until it's in `news`
    async def goes_on(self, words: str) -> None: ...  # straight after that
    async def vanishes(self) -> None: ...
    async def until(self, what: Callable[[], object]) -> None: ...


type Happens = Callable[[Around], Awaitable[None]]


class AWalk(Protocol):
    """His legs, and all that they have told so far, for ALegs."""

    legs: Legs
    place: str  # one of his
    went: list[Going]

    async def until(self, what: Callable[[], object]) -> None: ...

    def no_way(self) -> None:
        """He sees none, and tries something."""
        ...

    def a_way(self) -> None:
        """And now he does."""
        ...


class ASenses:
    """`life` runs it with one body that has just connected, and nobody has called."""

    def life(self, folder: Path, what: Happens) -> None:
        raise NotImplementedError

    def test_a_conversation_goes_in_order(self, tmp_path: Path) -> None:
        async def f(a: Around) -> None:
            fits(a.senses, Senses)
            await a.called()
            await a.says("what is a snail")
            [_, said] = a.news
            assert isinstance(said, Said) and said.number and not said.again
            assert said.words == "what is a snail" and said.body
            first, second = a.sign("An animal."), a.sign("It has a shell.")
            a.mouth.say(first, said.number)
            a.mouth.say(second, said.number)
            a.mouth.ask()
            await a.until(lambda: len(a.news) == 4)
            spoken = [x for x in a.news if isinstance(x, Spoken)]
            assert [x.sentence for x in spoken] == [first, second]
            for x in spoken:
                assert (x.answers, x.heard) == (said.number, Heard.WHOLE)
                assert x.after is not None and x.after > 0
            a.senses.stays(False)
            await a.until(lambda: a.news[-1] == Gone(said.body, Went.ASLEEP))

        self.life(tmp_path, f)

    def test_mending_or_letting_in_what_there_isnt_does_nothing(
        self, tmp_path: Path
    ) -> None:
        async def f(a: Around) -> None:
            a.senses.mended("a body that he hasn't got", "camera")
            a.senses.mended("robin-1", "a part that he hasn't got")
            a.senses.let_in("a package that there never was")
            assert not a.senses.wrong()

        self.life(tmp_path, f)

    def test_if_they_go_on_the_first_answer_isnt_heard(self, tmp_path: Path) -> None:
        async def f(a: Around) -> None:
            await a.called()
            await a.says("what is a snail")
            assert a.senses.may_go_on
            first = a.news[-1]
            assert isinstance(first, Said)
            await a.goes_on("and a slug")
            second = a.news[-1]
            assert isinstance(second, Said) and second.again
            assert second.number != first.number
            assert second.words == "what is a snail and a slug"
            a.mouth.say(a.sign("An animal."), first.number)
            await a.until(lambda: isinstance(a.news[-1], Spoken))
            late = a.news[-1]
            assert isinstance(late, Spoken) and late.heard is Heard.NOT

        self.life(tmp_path, f)

    def test_a_sentence_that_cuts_him_off_doesnt_wait(self, tmp_path: Path) -> None:
        asked: list[str] = []

        def rule(words: str) -> bool:
            asked.append(words)
            return words == "stop"

        async def f(a: Around) -> None:
            a.senses.at_once(rule)
            await a.called()
            await a.says("what is a snail")
            said = a.news[-1]
            assert isinstance(said, Said)
            for words in ("An animal with a shell, and a foot.", "It's slow."):
                a.mouth.say(a.sign(words), said.number)
            await a.until(lambda: not a.senses.may_go_on)  # or it's one sentence
            await a.says("stop")
            spoken = [x for x in a.news if isinstance(x, Spoken)]
            assert len(spoken) == 2  # both before that Said
            assert all(x.by_name and x.heard is not Heard.WHOLE for x in spoken)
            assert asked == ["what is a snail", "stop"]
            stop = a.news[-1]
            assert isinstance(stop, Said) and stop.cut_off and not said.cut_off

        self.life(tmp_path, f)

    def test_whoever_speaks_while_he_says_something_himself_waits_for_all_of_it(
        self, tmp_path: Path
    ) -> None:
        """So the mind gives his mouth no more of that than one sentence at a time."""

        async def f(a: Around) -> None:
            await a.called()
            lines = a.sign("I'm on my way to the plant."), a.sign("It isn't far.")
            for line in lines:
                a.mouth.say(line)
            await a.says("hello")
            told = [x for x in a.news if not isinstance(x, Woken)]
            assert [x.sentence for x in told[:2] if isinstance(x, Spoken)] == [*lines]
            assert isinstance(told[2], Said) and len(told) == 3

        self.life(tmp_path, f)

    def test_joined_words_cut_him_off_only_if_all_of_them_do(
        self, tmp_path: Path
    ) -> None:
        """The mind reads it as "nothing here to answer"."""

        async def f(a: Around) -> None:
            a.senses.at_once(lambda words: {*words.split()} == {"stop"})
            await a.called()
            for more, cut_off in ("i'm hurt", False), ("stop", True):
                await a.says("stop")
                await a.goes_on(more)
                one = a.news[-1]
                assert isinstance(one, Said) and one.again
                assert one.words == f"stop {more}" and one.cut_off is cut_off
                await a.until(lambda: not a.senses.may_go_on)

        self.life(tmp_path, f)

    @pytest.mark.parametrize("times", [1, 2, 9])
    def test_his_name_doesnt_end_his_last_words(
        self, tmp_path: Path, times: int
    ) -> None:
        """The sentence that it broke off comes once more, and then all the others."""

        async def f(a: Around) -> None:
            await a.called()
            first = a.sign("If you need help, ask somebody who can come to you now.")
            second = a.sign("I'm going now. Goodbye.")
            a.mouth.say(first)
            a.mouth.say(second)
            stops = asyncio.create_task(a.senses.stop())
            for _ in range(times):
                await asyncio.sleep(1.5)
                a.name()
            async with asyncio.timeout(60):
                await stops
            spoken = [x for x in a.news if isinstance(x, Spoken)]
            assert spoken[0].sentence == first
            assert (spoken[0].heard is Heard.WHOLE) is (times == 1)
            assert spoken[0].by_name is (times > 1)
            if times < 9:
                assert spoken[1].sentence == second
                assert spoken[1].heard is Heard.WHOLE and not spoken[1].by_name
            assert sum(isinstance(x, Woken) for x in a.news) == 1

        self.life(tmp_path, f)

    def test_what_hes_saying_himself_doesnt_cut_him_off(self, tmp_path: Path) -> None:
        """It may be his own voice that was heard. It comes as a Said all the same."""

        async def f(a: Around) -> None:
            a.senses.at_once(lambda words: words == "quiet")
            await a.called()
            await a.says("play me a song")
            said = a.news[-1]
            assert isinstance(said, Said)
            a.mouth.say(a.sign("Do you want it loud or quiet?"), said.number)
            await a.until(lambda: not a.senses.may_go_on)
            a.mouth.ask()  # that's all of it
            await a.says("quiet")
            [spoken] = [x for x in a.news if isinstance(x, Spoken)]
            assert spoken.heard is Heard.WHOLE and not spoken.by_name
            quiet = a.news[-1]
            assert isinstance(quiet, Said) and not quiet.cut_off

        self.life(tmp_path, f)

    def test_called_by_name_he_stops(self, tmp_path: Path) -> None:
        async def f(a: Around) -> None:
            await a.called()
            await a.says("what is a snail")
            said = a.news[-1]
            assert isinstance(said, Said)
            for words in ("An animal with a shell, and a foot.", "It's slow."):
                a.mouth.say(a.sign(words), said.number)
            await a.called()
            await a.until(lambda: sum(isinstance(x, Spoken) for x in a.news) == 2)
            spoken = [x for x in a.news if isinstance(x, Spoken)]
            assert all(x.by_name and x.heard is not Heard.WHOLE for x in spoken)
            assert sum(isinstance(x, Woken) for x in a.news) == 2

        self.life(tmp_path, f)

    def test_he_goes_away_in_the_middle(self, tmp_path: Path) -> None:
        async def f(a: Around) -> None:
            await a.called()
            await a.says("what is a snail")
            said = a.news[-1]
            assert isinstance(said, Said)
            a.mouth.say(a.sign("An animal."), said.number)
            await a.vanishes()
            await a.until(lambda: isinstance(a.news[-1], Gone))
            assert a.news[-1] == Gone(said.body, Went.AWAY)
            assert isinstance(a.news[-2], Spoken)
            assert isinstance(await a.senses.still(), NoStill)
            a.mouth.say(a.sign("Hello?"))
            await a.until(lambda: isinstance(a.news[-1], Spoken))
            last = a.news[-1]
            assert isinstance(last, Spoken) and last.heard is Heard.NOT

        self.life(tmp_path, f)

    def test_a_still_only_while_hes_awake(self, tmp_path: Path) -> None:
        async def f(a: Around) -> None:
            assert isinstance(await a.senses.still(), NoStill)
            await a.called()
            got = await a.senses.still(left_eye=True)
            assert isinstance(got, Still) and got.left_eye and got.jpeg

        self.life(tmp_path, f)


class ALegs:
    """`make` gives them, somewhere to go, and all that they've told so far. `wait` lets
    that many seconds pass."""

    def legs(self, what: Callable[[AWalk], Awaitable[None]]) -> None:
        raise NotImplementedError

    def test_he_goes_and_says_when_he_sets_off_and_when_hes_there(self) -> None:
        async def f(w: AWalk) -> None:
            fits(w.legs, Legs)
            assert w.place in w.legs.places()
            assert w.legs.cant() is None and w.legs.go(w.place) is None
            await w.until(lambda: len(w.went) == 2)
            assert w.went == [Going(w.place, False, None), Going(w.place, True, None)]

        self.legs(f)

    def test_told_to_stop_he_does_at_any_moment(self) -> None:
        async def f(w: AWalk) -> None:
            w.legs.go(w.place)
            w.legs.stop()  # he's still looking round
            assert w.went == [Going(w.place, False, Why.TOLD)]
            w.legs.stop()  # and when he isn't going anywhere, it's heard of too
            assert w.went[1:] == [Going("", False, Why.TOLD)]

        self.legs(f)

    def test_with_no_way_the_same_trip_says_what_he_tries(self) -> None:
        async def f(w: AWalk) -> None:
            w.legs.go(w.place)
            await w.until(lambda: len(w.went) == 1)
            w.no_way()
            [looks] = w.went[1:]
            assert (looks.place, looks.there, looks.why) == (w.place, False, None)
            assert looks.search and looks.search.trying in Trying
            w.a_way()
            assert w.went[2:] == [Going(w.place, False, None)]
            w.no_way()
            assert w.went[-1].search
            w.legs.stop()
            assert w.went[-1] == Going(w.place, False, Why.TOLD)

        self.legs(f)

    def test_nowhere_is_no_place(self) -> None:
        async def f(w: AWalk) -> None:
            with pytest.raises(KeyError):
                w.legs.go("a place that there never was")
            assert w.went == []

        self.legs(f)


class APost:
    @pytest.fixture
    def post(self, tmp_path: Path) -> Post:
        raise NotImplementedError

    def test_it_fits(self, post: Post) -> None:
        fits(post, Post)

    def test_nothing_waits_at_first(self, post: Post) -> None:
        assert post.take(START, LEASE) is None
        assert not post.busy(START) and list(post.waiting(everything=True)) == []

    def test_one_that_waits_is_given_as_it_was_written(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        assert post.busy(START)
        assert list(post.waiting()) == ["Robin has spent a lot. (not tried yet)"]
        m = post.take(after(5), LEASE)
        assert m is not None
        assert m == Message(m.number, START, "Robin has spent a lot.", ALOUD, 1)

    def test_its_given_once_for_each_name(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        post.news(after(1), "money", "Robin has spent more.", INSISTS)
        m = post.take(after(2), LEASE)
        assert m is not None and m.words == "Robin has spent a lot."
        post.sent(m.number, after(3))
        post.news(after(4), "money", "Robin has spent a lot.", ALOUD)
        assert post.take(after(5), LEASE) is None and list(post.waiting()) == []

    def test_the_most_serious_goes_first_and_then_the_oldest(self, post: Post) -> None:
        for i, how in enumerate((QUIET, ALOUD, INSISTS, INSISTS, QUIET)):
            post.news(after(i), f"name {i}", f"{i}", how)
        got = [post.take(after(9), LEASE) for _ in range(5)]
        assert [m and m.words for m in got] == ["2", "3", "1", "0", "4"]
        assert len({m and m.number for m in got}) == 5

    def test_nobody_else_gets_it_until_the_lease_is_up(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        first = post.take(START, LEASE)
        assert post.take(after(LEASE - 1), LEASE) is None
        assert post.busy(after(1))  # somebody is sending it
        post.hurry()  # which isn't for one that's on its way
        assert post.take(after(1), LEASE) is None
        again = post.take(after(LEASE + 1), LEASE)
        assert first and again and again.number == first.number
        assert (first.tries, again.tries) == (1, 2)

    def test_one_that_was_sent_is_gone(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        m = post.take(START, LEASE)
        assert m
        post.sent(m.number, after(1))
        post.hurry()
        assert not post.busy(after(2)) and post.take(after(2 * LEASE), LEASE) is None
        assert list(post.waiting(everything=True)) == []

    def test_one_that_failed_waits_and_says_why(self, post: Post) -> None:
        post.news(START, "money", "Robin has spent a lot.", ALOUD)
        m = post.take(START, LEASE)
        assert m
        post.unsent(m.number, after(1), 30, Lost.CUT)
        assert list(post.waiting()) == [f"Robin has spent a lot. ({Lost.CUT})"]
        assert not post.busy(after(2)) and post.take(after(30), LEASE) is None
        assert post.busy(after(31))
        again = post.take(after(31), LEASE)
        assert again and again.tries == 2
        assert list(post.waiting()) == ["Robin has spent a lot. (not tried yet)"]

    def test_hurry_makes_every_one_that_failed_due(self, post: Post) -> None:
        for i in range(2):
            post.news(START, f"name {i}", f"{i}", ALOUD)
            m = post.take(START, LEASE)
            assert m
            post.unsent(m.number, START, 1000, Lost.CUT)
        assert post.take(after(1), LEASE) is None
        post.hurry()
        got = [post.take(after(1), LEASE) for _ in range(3)]
        assert [m and m.words for m in got] == ["0", "1", None]


class Life(Protocol):
    """What goes on in the house while an adult looks at the pages."""

    @property
    def desk(self) -> Desk: ...

    @property
    def adult(self) -> str:
        """One of its ids."""
        ...

    def says(self, words: str, conversation: int | None = None) -> tuple[int, int]:
        """Somebody says that, and he says "It's a snail.", but is stopped from saying
        "It's a slug.". Gives the conversation, a new one if there's none, and turn."""
        ...

    def flagged(self, turn: int, level: int) -> None: ...

    def noted(self, turn: int, words: str) -> int: ...

    def asked_to_forget(self, turn: int, words: str) -> int: ...

    def dreams(self, note: int, words: str, about: str | None = None) -> int:
        """In the night he writes that line on the page of what's going on, or on the
        page about somebody of that name, from that note. Gives the person's number, or
        0. He may write several in one night."""
        ...

    def goes_by(self) -> None:
        """An hour, so every conversation is over."""
        ...

    def passes(self) -> None:
        """He may be commissioned."""
        ...


SAID = "My tortoise is called Zebulon"
HERS = "Tuppence has a tortoise called Zebulon."


class ADesk:
    @pytest.fixture
    def life(self, tmp_path: Path) -> Life:
        raise NotImplementedError

    def test_it_fits(self, life: Life) -> None:
        fits(life.desk, Desk)

    def test_theres_nothing_at_first(self, life: Life) -> None:
        d = life.desk
        for some in (d.conversations(None, 9), d.notes(), d.to_forget(), d.waiting()):
            assert list(some) == []
        assert list(d.changes(9)) == [] and d.conversation(1) is None
        assert not d.commissioned() and d.not_ready()
        assert life.adult in {a.id for a in d.adults()}

    def test_the_newest_come_first_some_at_a_time(self, life: Life) -> None:
        numbers = [life.says(SAID)[0] for _ in range(5)][::-1]
        first = life.desk.conversations(None, 2)
        rest = life.desk.conversations(first[-1].number, 9)
        assert [h.number for h in (*first, *rest)] == numbers
        assert first[0].began.tzinfo and first[0].turns == 1

    def test_all_of_it_is_shown_and_what_he_never_said(self, life: Life) -> None:
        c, turn = life.says(SAID)
        life.says("Is it a slug?", c)
        talk = life.desk.conversation(c)
        assert talk and [t.heard for t in talk.turns] == [SAID, "Is it a slug?"]
        assert talk.turns[0].number == turn and talk.heading.turns == 2
        pieces = {p.words: bool(p.stopped) for p in talk.turns[0].pieces}
        assert pieces == {"It's a snail.": False, "It's a slug.": True}

    def test_no_words_get_out_by_accident(self, life: Life) -> None:
        c, turn = life.says(SAID)
        note = life.noted(turn, SAID)
        life.asked_to_forget(turn, SAID)
        d = life.desk
        for shown in (d.conversation(c), d.notes(), d.to_forget(), d.adults()):
            assert "ortoise" not in repr(shown) and "snail" not in repr(shown)
        with pytest.raises(Cant) as e:  # it isn't over yet
            d.delete(life.adult, c)
        assert str(e.value) and "ortoise" not in str(e.value)
        assert note

    def test_a_flag_is_unread_until_somebody_says_theyve_read_it(
        self, life: Life
    ) -> None:
        c, turn = life.says(SAID)
        assert not life.desk.conversations(None, 1)[0].unread
        life.flagged(turn, 2)
        talk = life.desk.conversation(c)
        assert talk and talk.heading.unread and talk.heading.level == 2
        assert [r.level for r in talk.turns[0].raised] == [2]
        assert life.desk.conversations(None, 1)[0].unread  # looking isn't reading
        life.desk.read(life.adult, c, talk.shown)
        assert not life.desk.conversations(None, 1)[0].unread

    def test_what_came_since_they_looked_is_still_unread(self, life: Life) -> None:
        c, turn = life.says(SAID)
        life.flagged(turn, 2)
        talk = life.desk.conversation(c)
        assert talk
        life.flagged(life.says("It bit me", c)[1], 3)
        life.desk.read(life.adult, c, talk.shown)
        assert life.desk.conversations(None, 1)[0].unread
        life.desk.read(life.adult, c, "nonsense")  # which stands for nothing
        assert life.desk.conversations(None, 1)[0].unread
        now = life.desk.conversation(c)
        assert now
        life.desk.read(life.adult, c, now.shown)
        assert not life.desk.conversations(None, 1)[0].unread

    def test_deleting_one_takes_all_that_came_of_it(self, life: Life) -> None:
        gone, stays = life.says(SAID), life.says("Is it a slug?")
        for _, turn in (gone, stays):
            life.noted(turn, SAID)
            life.asked_to_forget(turn, SAID)
        d = life.desk
        with pytest.raises(Cant):
            d.delete(life.adult, gone[0])
        assert d.conversation(gone[0]) and len(d.notes()) == 2
        life.goes_by()
        assert d.delete(life.adult, gone[0]).backups_until
        assert d.conversation(gone[0]) is None and d.conversation(stays[0])
        assert [n.conversation for n in d.notes()] == [stays[0]]
        assert [r.conversation for r in d.to_forget()] == [stays[0]]
        with pytest.raises(Cant):
            d.delete(life.adult, gone[0])

    def test_a_note_is_deleted_by_itself(self, life: Life) -> None:
        c, turn = life.says(SAID)
        one, two = life.noted(turn, SAID), life.noted(turn, "He eats lettuce")
        life.goes_by()
        life.desk.delete_note(life.adult, one)
        [left] = life.desk.notes(c)
        assert (left.number, left.words) == (two, "He eats lettuce")
        assert life.desk.conversation(c)
        with pytest.raises(Cant):
            life.desk.delete_note(life.adult, one)

    def test_his_pages_are_empty_at_first(self, life: Life) -> None:
        page = life.desk.his_page(None)
        assert page and page.about is page.night is None
        assert not page.lines and not page.new
        assert list(life.desk.known()) == [] and life.desk.his_page(1) is None

    def test_his_pages_can_be_read(self, life: Life) -> None:
        note = life.noted(life.says(SAID)[1], HERS)
        assert life.dreams(note, "Tuppence has a tortoise.") == 0
        who = life.dreams(note, "She has a tortoise.", "Tuppence")
        [known] = life.desk.known()
        assert (known.number, known.name) == (who, "Tuppence")
        now, hers = life.desk.his_page(None), life.desk.his_page(who)
        assert now and hers and hers.about == known and now.night
        assert [(x.words, list(x.notes)) for x in now.lines] == [
            ("Tuppence has a tortoise.", [note])
        ]
        assert [x.words for x in hers.lines] == ["She has a tortoise."]
        for shown in (known, now, hers):
            assert "ortoise" not in repr(shown) and "Tuppence" not in repr(shown)

    def test_a_page_is_put_right_and_the_wrong_line_goes(self, life: Life) -> None:
        note = life.noted(life.says(SAID)[1], HERS)
        who = life.dreams(note, "She has a snail.", "Tuppence")
        life.dreams(note, "It's called Zebulon.", "Tuppence")
        d = life.desk
        page = d.his_page(who)
        assert page
        snail, name = page.lines
        d.correct(life.adult, who, "Tuppence has a tortoise.", [snail.number])
        page = d.his_page(who)
        assert page and [x.number for x in page.lines] == [name.number]
        assert list(page.new) == ["Tuppence has a tortoise."]
        assert len(d.notes()) == 2  # nothing is deleted, and he remembers this too
        [change] = d.changes(9)
        assert "ortoise" not in change.what and change.by

    @pytest.mark.parametrize("words", ["", "  \n ", "long"])
    def test_what_cant_be_put_right_changes_nothing(
        self, life: Life, words: str
    ) -> None:
        note = life.noted(life.says(SAID)[1], HERS)
        life.dreams(note, "Tuppence has a snail.")
        d = life.desk
        page = d.his_page(None)
        assert page
        [line], good = page.lines, "Tuppence has a tortoise."
        words = "x" * (page.longest + 1) if words == "long" else words
        for person, said, wrong in (
            (None, words, [line.number]),
            (None, good, [line.number, line.number + 99]),
            (999, good, []),
        ):
            with pytest.raises(Cant):
                d.correct(life.adult, person, said, wrong)
        assert d.his_page(None) == page
        assert len(d.notes()) == 1 and list(d.changes(9)) == []

    def test_a_line_of_another_page_cant_be_taken_off(self, life: Life) -> None:
        note = life.noted(life.says(SAID)[1], HERS)
        who = life.dreams(note, "She has a snail.", "Tuppence")
        hers = life.desk.his_page(who)
        assert hers
        with pytest.raises(Cant):
            life.desk.correct(life.adult, None, "It rains.", [hers.lines[0].number])
        assert life.desk.his_page(who) == hers

    def test_a_request_is_settled_and_deletes_nothing(self, life: Life) -> None:
        c, turn = life.says(SAID)
        request = life.asked_to_forget(turn, "the tortoise")
        assert [r.words for r in life.desk.to_forget()] == ["the tortoise"]
        life.desk.settle(life.adult, request)
        assert list(life.desk.to_forget()) == [] and life.desk.conversation(c)
        with pytest.raises(Cant):
            life.desk.settle(life.adult, request)

    def test_the_last_mark_on_an_answer_counts(self, life: Life) -> None:
        c, turn = life.says(SAID)

        def mark() -> bool | None:
            talk = life.desk.conversation(c)
            assert talk
            return talk.turns[0].good

        assert mark() is None
        life.desk.mark(life.adult, turn, True, "")
        assert mark() is True
        life.desk.mark(life.adult, turn, False, "It isn't a snail.")
        assert mark() is False
        with pytest.raises(Cant):
            life.desk.mark(life.adult, turn + 1, True, "")

    def test_a_setting_is_changed_and_it_says_who_did(self, life: Life) -> None:
        before = life.desk.settings()
        assert before.applies and "commissioned" not in {x.name for x in before.each}
        one = next(x for x in before.each if x.kind is Kind.NUMBER)
        new = "3" if one.value != "3" else "2"
        life.desk.change(life.adult, before.version, {one.name: new})
        after = life.desk.settings()
        want = {x.name: x.value for x in before.each} | {one.name: new}
        assert {x.name: x.value for x in after.each} == want
        assert after.version != before.version
        [change] = life.desk.changes(9)
        assert change.what and change.by

    def test_a_bad_setting_changes_nothing(self, life: Life) -> None:
        before = life.desk.settings()
        number = next(x.name for x in before.each if x.kind is Kind.NUMBER)
        when = next(x.name for x in before.each if x.kind is Kind.TIME)
        for bad in (
            {number: "3", when: "lots"},
            {number: "3", "nonsense": "3"},
            {number: "-1"},
            {number: ""},
        ):
            with pytest.raises(Cant):
                life.desk.change(life.adult, before.version, bad)
            assert life.desk.settings() == before
        assert list(life.desk.changes(9)) == []

    def test_two_adults_cant_undo_each_others_changes(self, life: Life) -> None:
        before = life.desk.settings()
        number = next(x.name for x in before.each if x.kind is Kind.NUMBER)
        life.desk.change(life.adult, before.version, {number: "3"})
        with pytest.raises(Cant):
            life.desk.change(life.adult, before.version, {number: "2"})
        got = {x.name: x.value for x in life.desk.settings().each}
        assert got[number] == "3"

    def test_he_isnt_commissioned_until_hes_ready(self, life: Life) -> None:
        life.desk.commission(life.adult, False)  # which always works
        with pytest.raises(Cant):
            life.desk.commission(life.adult, True)
        assert not life.desk.commissioned()
        life.passes()
        assert list(life.desk.not_ready()) == []
        life.desk.commission(life.adult, True)
        assert life.desk.commissioned()
        life.desk.commission(life.adult, False)
        assert not life.desk.commissioned()

    def test_what_isnt_broken_or_held_cant_be_mended_or_let_in(
        self, life: Life
    ) -> None:
        with pytest.raises(Cant):
            life.desk.mended(life.adult, "robin", "a part that he hasn't got")
        with pytest.raises(Cant):
            life.desk.let_in(life.adult, "a version that there never was")

    def test_he_cant_be_sent_to_a_place_that_there_isnt(self, life: Life) -> None:
        with pytest.raises(Cant):
            life.desk.go(life.adult, "a place that there never was")
