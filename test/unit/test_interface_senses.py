"""His ears, voice and eyes together, for his mind to use: robin.interface.senses.

The body is a pretend one that speaks and stops as the real one does, and the mind keeps
to between.py and thinks of nothing. Time costs nothing: test/interface_senses.py."""

import asyncio
import tempfile
from collections.abc import Iterator, Sequence
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest
from clockwork import START
from interface_body import PretendBody
from interface_ears import voice_of
from interface_senses import LOOKS, Trial, trial

from robin.between import (
    PERSON,
    Battery,
    Gone,
    Health,
    Heard,
    News,
    NoStill,
    Part,
    Said,
    Seen as Whom,
    Speaker,
    Spoken,
    Step,
    Still,
    TodaysVoice,
    Unwell,
    Went,
    Woken,
)
from robin.body import wire
from robin.body.wire import (
    Charge,
    Claude,
    Counted,
    Eye,
    Kept,
    Look,
    Move,
    Pose,
    Rest,
    Seen,
    Sleep,
    Speak,
    Stage,
    Stay,
    Trouble,
    Update,
    Updates,
    Wheels,
)
from robin.interface import faces
from robin.interface.faces_models import Box
from robin.interface.glance import Glance
from robin.interface.hearing import Samples
from robin.interface.learnt import Learnt, Numbers
from robin.interface.lessons import LINES, Lessons
from robin.interface.lines import Made
from robin.interface.say import SLEEPY
from robin.interface.senses import HisSenses
from robin.interface.todays_voices import Today
from robin.interface.together import BY_FACE, MOST
from robin.interface.whose_voice import Shelf, Voice, file, learnt, place

LONG = "This is a long sentence about snails and what they do all day."


@pytest.fixture
def short() -> Iterator[Path]:
    """A socket's path may only have 104 letters."""
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        yield Path(folder)


def kinds(news: list[tuple[float, News]]) -> list[str]:
    return [type(x).__name__ for _, x in news]


async def ask(t: Trial, words: str = "what is a snail") -> None:
    """He's called, and somebody asks him something."""
    await t.woken()
    t.ears.ends.add(words.split()[-1])
    t.body.hear(words)


async def speaking(t: Trial, body: PretendBody | None = None) -> None:
    n = len((body or t.body).spoke)
    await t.until(lambda: len((body or t.body).spoke) > n)
    await t.until(lambda: t.seconds(body))


# ---- a conversation ----


def test_hes_called_spoken_to_and_answers(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await ask(t)
        await t.settle(8)
        assert kinds(t.talker.news) == ["Woken", "Said", "Spoken"]
        [said] = t.talker.got(Said)
        assert (said.words, said.body, said.again) == ("what is a snail", "robin-1", 0)
        assert said.who.label == PERSON
        assert t.heard() == ["You said what is a snail."]
        [spoken] = t.talker.got(Spoken)
        assert (spoken.answers, spoken.heard) == (said.number, Heard.WHOLE)

    trial(tmp_path, f)


def test_the_delay_is_counted_from_the_end_of_their_words(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await ask(t)
        ended = t.body.clock() + 4 * 0.32
        await speaking(t)
        began = t.body.clock()
        await t.settle(5)
        [spoken] = t.talker.got(Spoken)
        after = spoken.after
        assert after == pytest.approx(began - ended, abs=0.1)

    trial(tmp_path, f)


@pytest.mark.parametrize(
    "words, named", [("robin what is a snail", True), ("what is robins egg", False)]
)
def test_he_says_whether_his_name_was_in_it(
    tmp_path: Path, words: str, named: bool
) -> None:
    async def f(t: Trial) -> None:
        await ask(t, words)
        await t.settle(6)
        assert t.talker.got(Said)[0].named == named

    trial(tmp_path, f)


def test_an_answer_of_many_sentences_is_said_in_order(tmp_path: Path) -> None:
    all_of_it = [f"This is sentence {n} of them." for n in "abcdef"]

    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: all_of_it
        t.talker.THINKS = 0.05
        await ask(t)
        await t.until(lambda: len(t.talker.said) == 6)
        await t.settle(0.8)  # time enough to make them all
        assert len(t.body.spoke) == 2  # no more is on its way than has to be
        await t.settle()
        assert t.heard() == all_of_it
        assert t.talker.spoken == [(x, Heard.WHOLE) for x in all_of_it]

    trial(tmp_path, f)


# ---- somebody who stops him ----


def test_called_by_name_he_stops_and_the_mind_hears_how_far_he_got(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG, "And another.", "And a third."]
        await ask(t)
        await speaking(t)
        await t.settle(1)
        t.body.call()
        before = t.seconds()
        await t.until(lambda: len(t.talker.got(Woken)) == 2, 0.3)
        await t.settle(5)
        assert t.seconds() == before  # not a sound more
        assert kinds(t.talker.news)[-3:] == ["Woken", "Spoken", "Spoken"]
        assert t.talker.spoken == [(LONG, Heard.PARTLY), ("And another.", Heard.NOT)]
        assert all(x.by_name for x in t.talker.got(Spoken))

    trial(tmp_path, f)


def test_a_sentence_thats_on_its_way_as_hes_called_isnt_heard(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await ask(t)
        await t.until(lambda: t.body.down and isinstance(t.body.down[0], Speak))
        t.body.call()
        await t.settle(5)
        assert sum(s for _, s in t.seconds()) < 0.1
        assert t.talker.spoken[0][1] is not Heard.WHOLE

    trial(tmp_path, f)


def test_after_that_he_answers_the_next_thing(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG if "snail" in s.words else "A slug."]
        await ask(t)
        await speaking(t)
        await t.settle(1.5)
        t.body.call()
        t.ears.ends.add("slug")
        t.body.hear("what is a slug")
        await t.settle(8)
        assert [w for w, _ in t.seconds()] == [LONG, "A slug."]
        assert kinds(t.talker.news)[-4:] == ["Woken", "Spoken", "Said", "Spoken"]

    trial(tmp_path, f)


def test_the_mind_can_hush_him_and_still_say_something(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG, "And another."]
        await ask(t)
        await speaking(t)
        await t.settle(0.8)
        t.talker.mouth.hush()
        t.talker.say("I had better not say that.", t.talker.got(Said)[0].number)
        await t.settle(6)
        assert t.heard() == ["I had better not say that."]
        assert t.talker.spoken[0] == (LONG, Heard.PARTLY)

    trial(tmp_path, f)


def test_a_body_that_never_says_how_far_it_got_holds_nothing_up(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        await ask(t)
        await speaking(t)
        t.body.answers = False
        t.talker.mouth.hush()
        await t.until(lambda: t.talker.spoken, 1.5)

    trial(tmp_path, f)


# ---- somebody who goes on ----


def test_nothing_is_heard_of_an_answer_once_they_have_gone_on(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG] if "slug" not in s.words else ["Both."]
        t.talker.THINKS = 0.1
        await ask(t)
        t.body.pause(1.0)
        t.ears.ends.add("slug")
        t.body.hear("and a slug")
        await t.settle(10)
        first, second = t.talker.got(Said)
        assert not first.again and second.again
        assert second.words == "what is a snail and a slug"
        assert t.heard() == ["Both."]
        at = [i for i, k in enumerate(kinds(t.talker.news)) if k in ("Said", "Spoken")]
        named = [kinds(t.talker.news)[i] for i in at]
        assert named == ["Said", "Spoken", "Said", "Spoken"]

    trial(tmp_path, f)


def test_he_doesnt_begin_while_somebody_is_talking(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.THINKS = 2.5
        await ask(t)
        await t.until(lambda: t.talker.got(Said))
        t.body.pause(1.4)
        t.body.hear("i also wanted to say that " * 2)
        await t.until(lambda: t.talker.said)
        assert t.senses.talking
        await t.until(lambda: not t.senses.talking)
        assert not t.seconds()

    trial(tmp_path, f)


def test_what_he_says_unasked_doesnt_wait(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await t.woken()
        t.body.hear("i also wanted to say that " * 3)
        await t.until(lambda: t.senses.talking)
        t.talker.say("Goodbye.")
        await speaking(t)
        assert t.senses.talking

    trial(tmp_path, f)


def test_whats_said_while_he_answers_waits_until_hes_done(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG] if "snail" in s.words else ["Yes."]
        await ask(t)
        await speaking(t)
        await t.settle(1)
        t.ears.ends.add("wet")
        t.body.hear("are they wet")
        await t.settle(12)
        assert kinds(t.talker.news) == ["Woken", "Said", "Spoken", "Said", "Spoken"]
        assert t.heard() == [LONG, "Yes."]

    trial(tmp_path, f)


# ---- somebody whom the mind hasn't heard yet, when he's stopped ----


def test_what_was_said_while_he_answers_isnt_lost_if_hes_stopped(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: 4 * [LONG]
        await ask(t)
        await speaking(t)
        await t.settle(1)
        t.ears.ends |= {"hurt", "wet"}
        t.body.hear("i am hurt")
        t.body.pause(1.5)
        t.body.hear("are they wet")
        await t.settle(5)
        assert len(t.talker.got(Said)) == 1
        assert t.talker.mouth.busy
        assert [x.words for x in t.senses.unread()] == ["i am hurt", "are they wet"]
        assert t.senses.unread() == []
        await t.settle(20)
        assert len(t.talker.got(Said)) == 1, "it came twice"

    trial(tmp_path, f)


def test_nor_what_waits_while_the_mind_is_busy(tmp_path: Path) -> None:
    """All the other news stays, in its order, and so does its end."""

    async def f(t: Trial) -> None:
        t.running.pop().cancel()
        await asyncio.sleep(0)
        news = t.senses.news()
        t.body.call()
        assert isinstance(await anext(news), Woken)
        t.senses.stays(True)
        t.ears.ends.add("hurt")
        t.body.hear("i am hurt")
        await t.settle(2)
        t.body.call()
        await t.settle(0.2)
        t.talker.say(LONG)
        await speaking(t)
        await t.settle(0.5)
        t.body.hear("i am still hurt")
        await t.settle(1.6)
        assert t.talker.mouth.busy
        found = [x.words for x in t.senses.unread()]
        assert found == ["i am hurt", "i am still hurt"]
        await t.senses.stop()
        await t.until(t.running[0].done)
        assert t.senses.unread() == []
        async with asyncio.timeout(60):
            left = [type(x).__name__ async for x in news]
        assert left == ["Woken", "Spoken", "Gone"]

    trial(tmp_path, f)


def test_before_he_has_a_mouth_there_is_nothing(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        folder = tmp_path / "another"
        new = HisSenses(t.parts, folder, ["robin-1"], LOOKS, {}, t.mind.post)
        assert new.unread() == []

    trial(tmp_path, f)


# ---- somebody who stops his talking, but not by his name ----


def test_what_cuts_him_off_is_heard_at_once(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG, LONG] if "snail" in s.words else []
        t.senses.at_once(lambda words: words == "goodbye robin")
        await ask(t)
        await speaking(t)
        await t.settle(1)
        t.ears.ends.add("robin")
        t.body.hear("goodbye robin")
        await t.until(lambda: len(t.talker.got(Said)) == 2, 1.5)  # 0.64 s are its words
        assert kinds(t.talker.news)[-3:] == ["Spoken", "Spoken", "Said"]
        before = t.seconds()
        await t.settle(5)
        assert t.seconds() == before  # not a sound more

    trial(tmp_path, f)


def test_a_first_half_that_cut_him_off_doesnt_count_for_both(tmp_path: Path) -> None:
    """They go on before he has said how far he got, so the mind never had it alone. If
    it took this for a "stop", it would say nothing to somebody who's hurt."""

    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG] if "snail" in s.words else []
        t.senses.at_once(lambda words: words == "stop")
        await ask(t)
        await speaking(t)
        await t.settle(2)
        t.body.answers = False
        t.ears.ends |= {"stop", "hurt"}
        t.body.hear("stop")
        t.body.pause(0.4)
        t.body.hear("I'm hurt")
        await t.until(lambda: len(t.talker.got(Said)) == 2, 10)
        last = t.talker.got(Said)[-1]
        assert last.words == "stop I'm hurt" and not last.cut_off
        assert all(x.by_name for x in t.talker.got(Spoken))

    trial(tmp_path, f)


def test_his_own_voice_doesnt_cut_him_off(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        tale = "And then the fox said: Stop it! But the snail went on, and on."
        t.talker.answer = lambda s: [tale] if "snail" in s.words else []
        t.senses.at_once(lambda words: words.startswith("stop"))
        await ask(t)
        await speaking(t)
        await t.settle(1)
        t.ears.ends |= {"it", "now"}
        t.body.hear("stop it")
        await t.settle(10)
        assert t.heard() == [tale]

    trial(tmp_path, f)


# ---- was it meant for him? ----

# At his LETTER a letter this takes as long as his pretend ears take to hear it.
SLOWLY = "Snails go slowly, eat plants, leave silver behind."
AS_HEARD = "snails go slowly eat plants leave silver behind"


async def hears_himself(t: Trial) -> None:
    """He's asked something, and his microphones pick up his answer."""
    t.talker.answer = lambda s: [SLOWLY] if s.words.endswith("snail") else []
    t.talker.THINKS = 2.5  # or it would be heard as one with the question
    t.ears.ends.add("behind")
    await ask(t)
    await speaking(t)
    t.body.hear(AS_HEARD)


def test_the_words_come_with_what_he_can_tell_of_them(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await ask(t)
        await t.until(lambda: t.talker.got(Spoken))
        await t.settle(2)
        t.body.direction = -70
        t.ears.ends.add("news")
        t.body.hear("here is the news")
        await t.until(lambda: len(t.talker.got(Said)) == 2)
        first, second = (x.clues for x in t.talker.got(Said))
        assert first and second
        assert first.same_place is not False and first.since is None
        assert second.same_place is False and not second.over_him
        assert second.since == pytest.approx(2, abs=0.3)
        assert first.seen is None and second.seen is None

    trial(tmp_path, f)


SIZE = 1920, 1080
JOINTS = "holding", "holding", "holding"
AHEAD = Glance(SIZE, (Box(910, 480, 100, 100),), None, 0)  # a face, straight ahead


async def films(t: Trial, seconds: float, shows: bytes = b"a face") -> None:
    """10 pictures a second, as his body sends them."""
    for _ in range(round(seconds * 10)):
        t.body.picture(Eye.RIGHT, False, shows)
        await asyncio.sleep(0.1)


async def eyes_open(t: Trial) -> None:
    t.sees[b"a face"] = AHEAD
    t.body.direction = 0
    t.body.tell(Pose(t.body.clock(), (0, 0, 0), JOINTS, True, False))
    await t.woken()
    t.ears.ends |= {"snail", "wet"}


def test_who_is_seen_where_a_voice_comes_from(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await eyes_open(t)
        t.body.hear("what is a snail")
        await films(t, 3)
        t.body.direction = -80
        t.body.hear("are they wet")
        await films(t, 6)
        first, second = (x.clues for x in t.talker.got(Said))
        assert first and first.seen == {Whom.SOMEBODY}
        assert second and second.seen is None

    trial(tmp_path, f)


@pytest.mark.parametrize("moved", [False, True])
def test_when_hes_moved_every_direction_is_forgotten(
    tmp_path: Path, moved: bool
) -> None:
    async def f(t: Trial) -> None:
        t.sees[b"moved"] = Glance(SIZE, (), None, 200)
        await eyes_open(t)
        t.body.hear("what is a snail")
        await films(t, 8)
        assert t.talker.got(Spoken)  # so he's talking to whoever asked
        await films(t, 0.5, b"moved" if moved else b"a face")
        t.body.hear("are they wet")
        await t.settle(3)
        clues = t.talker.got(Said)[-1].clues
        assert clues
        if moved:
            assert clues.same_place is None and clues.seen is None
        else:
            assert clues.same_place and clues.seen == {Whom.SOMEBODY}

    trial(tmp_path, f)


def test_and_when_he_has_rolled(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await eyes_open(t)
        await films(t, 2)
        for mm in (0, 300):
            still = "ready", "", 0, (), "", (), (0, 0), (mm, mm), 1, 4000, 12000
            t.body.tell(Wheels(t.body.clock(), *still))
        await t.settle(0.2)
        t.body.hear("what is a snail")
        await t.settle(3)
        [said] = t.talker.got(Said)
        assert said.clues and said.clues.same_place is None and said.clues.seen is None

    trial(tmp_path, f)


def test_if_his_seeing_crashes_he_hears_all_the_same(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.breaks_seeing = 1
        await eyes_open(t)
        await films(t, 3)
        assert len(t.crashes) == 1 and not t.talker.got(Unwell)
        t.body.hear("what is a snail")
        await films(t, 3)
        [said] = t.talker.got(Said)
        assert said.clues and said.clues.seen == {Whom.SOMEBODY}

    trial(tmp_path, f)


def test_when_he_wakes_he_looks_afresh(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await eyes_open(t)
        await films(t, 2)
        t.talker.wants_it(False)
        await t.until(lambda: t.talker.got(Gone))
        t.body.call()
        await t.settle(0.3)
        t.body.hear("snail")
        await t.settle(3)
        [said] = t.talker.got(Said)
        assert said.clues and said.clues.seen is None

    trial(tmp_path, f)


def test_his_own_voice_never_reaches_the_mind(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await hears_himself(t)
        await t.settle(10)
        assert [x.words for x in t.talker.got(Said)] == ["what is a snail"]
        assert t.heard() == [SLOWLY]

    trial(tmp_path, f)


def test_if_somebody_goes_on_from_his_own_words_the_mind_gets_them(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        t.ears.ends.add("hurt")
        await hears_himself(t)
        t.body.pause(0.5)
        t.body.hear("I'm hurt")
        await t.settle(10)
        last = t.talker.got(Said)[-1]
        assert last.words == f"{AS_HEARD} I'm hurt"
        assert not last.again  # the mind never had the first part
        assert last.clues and last.clues.over_him

    trial(tmp_path, f)


def test_words_that_wait_arent_lost_when_his_own_are_dropped(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG, SLOWLY, LONG] if "snail" in s.words else []
        t.talker.THINKS = 2.5
        t.ears.ends |= {"behind", "hurt", "me"}
        await ask(t)
        await speaking(t)
        t.body.hear("I'm hurt")
        await t.until(lambda: len(t.body.started) == 2)
        t.body.hear(AS_HEARD)
        t.body.pause(0.5)
        t.body.hear("and me")
        await t.settle(15)
        words = [x.words for x in t.talker.got(Said)]
        assert words[1:] == ["I'm hurt", f"{AS_HEARD} and me"]

    trial(tmp_path, f)


def test_what_stops_him_is_never_dropped(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.senses.at_once(lambda words: "silver" in words)
        await hears_himself(t)
        await t.settle(10)
        assert [x.words for x in t.talker.got(Said)][1:] == [AS_HEARD]

    trial(tmp_path, f)


def test_if_the_rule_breaks_nothing_is_dropped(tmp_path: Path) -> None:
    def broken(words: str) -> bool:
        raise RuntimeError("the rule broke")

    async def f(t: Trial) -> None:
        t.senses.at_once(broken)
        await hears_himself(t)
        await t.settle(10)
        assert [x.words for x in t.talker.got(Said)][1:] == [AS_HEARD]

    trial(tmp_path, f)


def test_a_new_waking_knows_nothing_of_the_last_one(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await ask(t)
        await t.until(lambda: t.talker.got(Spoken))
        t.talker.wants_it(False)
        await t.until(lambda: t.talker.got(Gone))
        await t.settle(1)
        t.body.call()
        await t.settle(1)
        t.body.hear("what is a snail")
        await t.until(lambda: len(t.talker.got(Said)) == 2)
        clues = t.talker.got(Said)[-1].clues
        assert clues and clues.since is None

    trial(tmp_path, f)


def test_whats_said_before_he_has_begun_replaces_his_answer(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG] if "snail" in s.words else ["Yes."]
        t.talker.THINKS = 4
        await ask(t)
        t.body.pause(1.5)
        t.ears.ends.add("wet")
        t.body.hear("are they wet")
        await t.settle(15)
        assert not t.talker.got(Said)[1].again
        assert t.heard() == ["Yes."]

    trial(tmp_path, f)


# ---- only what's signed, and only what can be said ----


def test_nothing_of_a_sentence_with_something_unsayable_is_heard(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        t.voice.refuses = "3/7ths"
        t.talker.answer = lambda s: ["It is 3/7ths.", "So a bit less than half."]
        await ask(t)
        await t.settle(8)
        assert t.talker.unsayable == ["It is 3/7ths."]
        assert [w for w, _ in t.seconds()] == ["So a bit less than half."]
        assert len(t.body.told(Speak)) == 1
        assert len(t.talker.spoken) == 1

    trial(tmp_path, f)


def test_a_fixed_line_needs_no_voice(tmp_path: Path) -> None:
    line = Made("Good night.", False, b"\x07\x00" * 24000)

    async def f(t: Trial) -> None:
        await t.woken()
        t.voice.breaks = "crash"
        t.talker.say("This one will crash him.")
        await t.until(lambda: t.talker.got(Unwell))
        t.talker.say("Good night.")
        await t.settle(0.9)
        assert t.body.speaker.heard.endswith(line.sound)

    trial(tmp_path, f, {line.words: line})


def test_a_sentence_with_his_name_in_it_says_so(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await t.woken()
        t.talker.say("You say Hello Robin to wake me.")
        t.talker.say("That's all.")
        await t.settle(6)
        assert [m.named for m in t.body.told(Speak)] == [True, False]

    trial(tmp_path, f)


def test_only_his_own_looks_and_only_one_mouth(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        with pytest.raises(ValueError):
            t.senses.mouth(t.mind.signs, ())
        with pytest.raises(KeyError):
            t.talker.mouth.look("furious")

    trial(tmp_path, f)


# ---- how he looks ----


def test_he_looks_as_he_is_and_as_the_mind_says(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        def answer(s: Said) -> list[str]:
            t.talker.mouth.look("pleased")
            return ["A snail.", "And its shell."]

        t.talker.answer = answer
        await ask(t)
        await t.settle(8)
        looks = [next(n for n in LOOKS if LOOKS[n] == m) for m in t.body.told(Look)]
        assert looks == [
            "listening",
            "thinking",
            "pleased",
            "speaking",
            "listening",
        ]

    trial(tmp_path, f)


def test_he_turns_to_whoever_speaks_unless_his_head_was_moved(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        def answer(s: Said) -> list[str]:
            t.talker.mouth.look("look: speaker")
            return ["Hello."]

        t.talker.answer = answer
        await ask(t)
        await t.settle(5)
        [move] = t.body.told(Move)
        assert move.angle[2] == 12.0  # where the voice came from
        pose = wire.Pose(t.body.clock(), (0, 0, 0), ("on", "on", "on"), True, True)
        t.body.tell(pose)
        t.body.hear("what is a snail")
        await t.settle(5)
        assert len(t.body.told(Move)) == 1

    trial(tmp_path, f)


# ---- awake and asleep ----


def test_hes_kept_awake_for_as_long_as_theres_a_conversation(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await t.woken()
        for _ in range(4):
            t.body.hear("mumble")
            await t.settle(15)
        stays = t.body.when(Stay)
        gaps = [b - a for a, b in zip(stays, stays[1:], strict=False)]
        assert len(stays) >= 6 and all(9 < g < 11 for g in gaps)
        assert not t.talker.got(Gone)
        t.senses.stays(False)
        await t.settle(20)
        assert t.body.when(Stay) == stays
        assert [x.how for x in t.talker.got(Gone)] == [Went.ASLEEP]

    trial(tmp_path, f)


def test_no_conversation_no_stay(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.stays = False
        await t.woken()
        await t.settle(15)
        assert not t.body.told(Stay) and t.talker.got(Gone)

    trial(tmp_path, f)


def test_a_goodbye_is_heard_whole_before_he_sleeps(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG]
        await ask(t)
        await speaking(t)
        t.talker.mouth.hush()  # it cuts off an answer
        t.talker.say("I'm going to sleep now. Goodbye.")
        t.senses.stays(False)
        await t.settle(6)
        assert t.heard() == ["I'm going to sleep now. Goodbye."]
        assert kinds(t.talker.news)[-3:] == ["Spoken", "Spoken", "Gone"]
        over = t.talker.news[-2][0]
        assert t.body.when(Sleep)[0] > over  # or his eyes would close as he says it

    trial(tmp_path, f)


def test_if_the_mind_dies_he_falls_asleep_and_nobody_says_that_claude_is_well(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        t.senses.claude(Health.OK)
        await t.woken()
        t.running.pop().cancel()
        died = t.loop.time()
        await t.settle(700)
        assert max(t.body.when(Stay)) - died < 11
        assert t.body.told(Sleep)
        assert max(t.body.when(Claude)) - died < 11

    trial(tmp_path, f)


# ---- it breaks ----


def test_he_goes_away_in_the_middle_and_comes_back(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG]
        await ask(t)
        await speaking(t)
        t.body.vanish()
        await t.settle(2)
        assert kinds(t.talker.news)[-2:] == ["Spoken", "Gone"]
        assert t.talker.spoken == [(LONG, Heard.UNKNOWN)]
        assert t.talker.got(Gone)[0].how is Went.AWAY
        again = PretendBody(t.ears, voice=5000)
        t.connect(again)
        await t.settle(1)
        again.call()
        again.hear("what is a snail")
        await t.settle(10)
        assert t.heard(again) == [LONG]
        after = t.talker.got(Spoken)[-1].after
        assert after is not None and 0 < after < 5  # though his clock has jumped

    trial(tmp_path, f)


def test_when_another_body_is_called_the_first_has_gone_before_that(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        other = PretendBody(t.ears, "robin-2", voice=900)
        t.connect(other)
        t.talker.answer = lambda s: [LONG]
        await ask(t)
        await speaking(t)
        other.call()
        await t.settle(3)
        assert kinds(t.talker.news)[-3:] == ["Spoken", "Gone", "Woken"]
        assert t.talker.got(Gone)[0].body == "robin-1"
        assert t.talker.got(Woken)[-1].body == "robin-2"
        assert t.body.told(Sleep)
        other.hear("what is a snail")
        await t.settle(8)
        assert t.heard(other) == [LONG]

    trial(tmp_path, f)


def test_one_that_goes_leaves_the_others_alone(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        second, third = (PretendBody(t.ears, f"robin-{n}") for n in (2, 3))
        t.connect(second)
        t.connect(third)
        await t.settle(0.5)
        third.call()
        await t.settle(0.5)
        third.hear("what is a snail")
        t.ears.ends.add("snail")
        await speaking(t, third)
        second.vanish()
        await t.settle(5)
        assert t.heard(third) and not t.talker.got(Gone)
        assert t.talker.spoken == [("You said what is a snail.", Heard.WHOLE)]

    trial(tmp_path, f)


def test_what_he_was_still_working_out_goes_with_him(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.slow["ears"] = 0.05  # so all of it is still waiting when he goes
        await ask(t)
        await t.settle(2)
        assert not t.talker.got(Said)
        t.body.vanish()
        await t.settle(20)
        assert kinds(t.talker.news) == ["Woken", "Gone"]

    trial(tmp_path, f)


def test_his_voice_crashes_and_comes_back(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.voice.breaks = "crash"
        t.talker.answer = lambda s: ["Here he will crash.", "And this comes too."]
        await ask(t)
        await t.until(lambda: t.talker.got(Unwell))
        assert t.talker.got(Unwell) == [Unwell(Part.VOICE, well=False)]
        await t.settle(0.3)
        assert t.body.told(Look)[-1] == SLEEPY
        await t.until(lambda: len(t.talker.got(Unwell)) == 2)
        await t.settle(0.1)
        assert t.body.told(Look)[-1] != SLEEPY
        assert t.talker.spoken[0] == ("Here he will crash.", Heard.PARTLY)
        t.talker.say("And now I am back.")
        await t.settle(3)
        assert t.heard()[-1] == "And now I am back."
        assert len(t.crashes) == 1

    trial(tmp_path, f)


def test_his_hearing_crashes_and_comes_back(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await t.woken()
        t.breaks_hearing = 1
        await t.until(lambda: len(t.talker.got(Unwell)) == 2)
        assert [x.well for x in t.talker.got(Unwell)] == [False, True]
        assert SLEEPY in t.body.told(Look)
        t.ears.ends.add("snail")
        t.body.hear("what is a snail")
        await t.settle(5)
        assert t.heard()

    trial(tmp_path, f)


# ---- pictures ----


def test_a_still_when_the_mind_asks_and_never_one_from_his_video(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        assert isinstance(await t.senses.still(), NoStill)  # he's asleep
        await t.woken()
        t.body.picture(Eye.RIGHT, False, b"video")
        assert await t.senses.still() == Still(b"a still", False)
        assert await t.senses.still(True, True) == Still(b"a still, large", True)
        t.body.stills = False
        assert await t.senses.still() == NoStill("its light went out")

    trial(tmp_path, f)


def test_no_still_if_he_falls_asleep_or_says_nothing(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await t.woken()
        t.body.stills = False
        t.loop.call_later(0.1, lambda: t.body.attention.rest("tired"))
        assert await t.senses.still() == NoStill("he fell asleep")

    trial(tmp_path, f)


# ---- what he does by himself ----


def update(stage: Stage, id: str = "", why: str = "") -> Update:
    packages = (wire.Package("snails", "1", "2"),) if id else ()
    return Update(stage, id, packages, why, "", "card-a", 5.0)


def trouble() -> Trouble:
    seen = Seen("camera", "left", "gone", True, 1, (5.0,))
    return Trouble("run", (seen,), (), (), 60.0, 0, 0)


@pytest.mark.parametrize("awake", [True, False])
def test_an_update_is_answered_at_once_whatever_hes_doing(
    tmp_path: Path, awake: bool
) -> None:
    async def f(t: Trial) -> None:
        if awake:
            t.talker.answer = lambda s: [LONG]
            await ask(t)
            await speaking(t)
        t.body.tell(update(Stage.STARTING, "abc"))
        await t.until(lambda: t.body.told(Updates), 0.2)
        assert t.body.told(Updates)[0].noted == "abc"
        await t.settle(5)
        assert t.heard() == [LONG] * awake

    trial(tmp_path, f)


def test_the_adults_hear_of_an_update_that_he_never_came_back_from(
    tmp_path: Path,
) -> None:
    async def f(t: Trial) -> None:
        t.body.tell(update(Stage.STARTING, "abc"))
        await t.settle(1)
        t.body.vanish()
        await t.settle(2000)
        assert any("robin-1" in x for x in t.mind.post.waiting(True))

    trial(tmp_path, f)


def test_versions_that_cant_be_read_are_left_alone(tmp_path: Path) -> None:
    file = tmp_path / "versions.json"
    file.write_text("{not json")

    async def f(t: Trial) -> None:
        t.body.tell(update(Stage.STARTING, "abc"))
        await t.settle(100)
        t.senses.let_in("snails")
        assert not t.body.told(Updates)
        assert file.read_text() == "{not json"
        assert "updates" in t.mind.post.waiting(True)[0]

    trial(tmp_path, f)


def test_faults_that_cant_be_read_are_put_aside(tmp_path: Path) -> None:
    (tmp_path / "faults.json").write_text("[1")

    async def f(t: Trial) -> None:
        t.body.tell(trouble())
        await t.settle(1)
        [fault] = t.senses.wrong()
        assert (fault.part, fault.side) == ("camera", "left")
        [old] = tmp_path.glob("faults.json.unreadable-*")
        assert old.read_text() == "[1"
        assert "faults" in t.mind.post.waiting(True)[0]

    trial(tmp_path, f)
    assert "camera" in (tmp_path / "faults.json").read_text()  # once he has stopped


def test_what_an_adult_has_repaired_is_off_the_list_unless_its_still_wrong(
    tmp_path: Path,
) -> None:
    def camera(times: int, there: bool) -> Trouble:
        ago = tuple(float(5 * i) for i in range(1, times + 1))
        seen = Seen("camera", "left", "gone", there, times, ago)
        return Trouble("run", (seen,), (), (), 60.0, 0, 0)

    async def f(t: Trial) -> None:
        t.body.tell(camera(3, True))
        await t.settle(1)
        t.senses.mended("robin-1", "camera")
        assert [x.part for x in t.senses.wrong()] == ["camera"]
        t.body.tell(camera(6, False))  # it has kept coming and going
        await t.settle(1)
        assert [x.part for x in t.senses.wrong()] == ["camera"]
        t.senses.mended("robin-1", "camera")
        assert t.senses.wrong() == []

    trial(tmp_path, f)


def test_what_an_adult_lets_in_is_no_longer_held_back(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.body.tell(update(Stage.TROUBLE, "abc", "it didn't start"))
        await t.settle(1)
        assert [x.name for x in t.body.told(Updates)[-1].held] == ["snails"]
        t.senses.let_in("snails")
        t.body.tell(update(Stage.FINE))
        await t.settle(1)
        assert not t.body.told(Updates)[-1].held

    trial(tmp_path, f)


def test_his_battery_is_answered_and_the_mind_is_told(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        kept = Kept(0, 0, None, 0)
        t.body.tell(Charge(wire.Step.ASK, 0.2, False, True, kept))
        await t.settle(0.5)
        assert len(t.body.told(Counted)) == 1
        assert t.talker.got(Battery) == [Battery(Step.ASK, 0.2, False, "robin-1")]

    trial(tmp_path, f)


def test_a_goodbye_comes_from_the_body_whose_battery_it_is(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        other = PretendBody(t.ears, "robin-2")
        t.connect(other)
        await t.settle(0.5)
        kept = Kept(0, 0, None, 0)
        other.tell(Charge(wire.Step.SLEEP, 0.02, False, False, kept))
        await t.until(lambda: t.talker.got(Battery))
        t.talker.say("My battery is empty. Goodbye.")
        await t.settle(4)
        assert t.heard(other) == ["My battery is empty. Goodbye."] and not t.heard()

    trial(tmp_path, f)


def test_how_claude_is_is_repeated(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.senses.claude(Health.TROUBLE)
        await t.settle(1500)
        times = t.body.when(Claude)
        assert len(times) == 3 and times[1] - times[0] < 600
        late = PretendBody(t.ears, "robin-2")
        t.connect(late)
        await t.settle(1)
        assert late.told(Claude)

    trial(tmp_path, f)


def test_to_stop_he_finishes_what_hes_saying(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG]
        await ask(t)
        await speaking(t)
        await t.senses.stop()
        await t.until(lambda: all(x.done() for x in t.running))
        assert t.heard() == [LONG]

    trial(tmp_path, f)


def test_turned_off_he_lays_his_head_down_in_every_body(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        other = PretendBody(t.ears, "robin-2")  # asleep, and its head may still be up
        t.connect(other)
        await t.settle(0.5)
        t.talker.answer = lambda s: [LONG]
        await ask(t)
        await speaking(t)
        await t.senses.stop(off=True)
        await t.senses.stop()  # which doesn't take it back
        await t.until(lambda: all(x.done() for x in t.running))
        assert t.heard() == [LONG]
        assert t.body.told(Rest) and other.told(Rest)
        assert t.body.when(Rest)[0] > t.talker.news[-2][0]  # he has said it all

    trial(tmp_path, f)


def test_if_he_only_starts_again_his_head_stays_up(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await t.woken()
        await t.senses.stop()
        await t.until(lambda: all(x.done() for x in t.running))
        assert t.body.told(Sleep) and not t.body.told(Rest)

    trial(tmp_path, f)


def test_last_words_that_his_name_didnt_break_off_arent_said_again(
    tmp_path: Path,
) -> None:
    """His microphone board may have gone, and the speaker is on the same one."""

    async def f(t: Trial) -> None:
        t.talker.answer = lambda s: [LONG]
        await ask(t)
        await speaking(t)
        stops = asyncio.create_task(t.senses.stop())
        await t.settle(1)
        t.body.mouth.hush()
        assert await t.until(stops.done, 5) < 2
        assert len(t.body.told(Speak)) == 1
        assert t.talker.got(Spoken)[-1].heard is Heard.PARTLY

    trial(tmp_path, f)


def test_times_are_the_macs_own(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.body.tell(trouble())
        await t.settle(1)
        since = t.senses.wrong()[0].since
        assert abs(since - START) < timedelta(seconds=10)
        assert since.utcoffset() == START.utcoffset()

    trial(tmp_path, f)


# ---- whose voice it is ----

ADULTS = {"marigold": "Marigold"}
SENTENCE = "what do you know about the snails in our garden wall"


def knows(folder: Path) -> Shelf:
    place(folder).mkdir(parents=True)
    np.save(file(folder, "marigold"), voice_of(1)[None])
    return Shelf(folder, ADULTS)


async def told(t: Trial, like: float) -> Speaker:
    t.ears.voice = lambda _: voice_of(1, like)
    await ask(t, SENTENCE)
    await t.until(lambda: t.talker.got(Said))
    return t.talker.got(Said)[-1].who


@pytest.mark.parametrize("like", [0.9, 0.5, 0.3, 0.0])
def test_the_mind_hears_whose_voice_it_probably_was(
    tmp_path: Path, like: float
) -> None:
    async def f(t: Trial) -> None:
        who = await told(t, like)
        assert not who.both
        if like < 0.4:  # so it may be a child
            assert who == Speaker(PERSON, 1.0)
        else:
            assert who.label == "Marigold"
            assert who.sure == pytest.approx(0.842 if like == 0.5 else MOST, abs=0.001)

    trial(tmp_path, f, known=knows(tmp_path))


def test_until_names_are_switched_on_everybody_is_somebody(short: Path) -> None:
    async def f(t: Trial) -> None:
        assert await told(t, 1.0) == Speaker(PERSON, 1.0)
        assert not t.ears.voices  # nor is anything made of their voice

    knows(short)
    trial(short, f, lessons=Lessons(short, ADULTS, lambda: 0))


def test_nor_are_numbers_made_of_it_if_he_knows_no_voice(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        assert await told(t, 1.0) == Speaker(PERSON, 1.0)
        assert not t.ears.voices

    trial(tmp_path, f, known=Shelf(tmp_path, ADULTS))


def test_if_the_voices_cant_be_read_he_answers_all_the_same(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        assert await told(t, 1.0) == Speaker(PERSON, 1.0)
        assert t.crashes

    known = knows(tmp_path)
    file(tmp_path, "marigold").write_bytes(b"junk")
    trial(tmp_path, f, known=known)


# ---- whose faces he sees ----

ALL = {"marigold": "Marigold", "tuppence": "Tuppence"}  # a child's counts as well


def face_of(who: int) -> faces.Look:
    return faces.Look(np.eye(512, dtype=np.float32)[who], 22)


def learnt_faces(folder: Path) -> Learnt:
    (folder / "faces").mkdir()
    for n, who in enumerate(ALL):
        np.save(folder / "faces" / f"{who}.npy", face_of(n).numbers[None])
    return Learnt(folder / "faces", ALL)


AT_LEFT = Box(280, 480, 80, 80)  # some 45 degrees


async def heard_and_seen(t: Trial, *shows: bytes, then: float = 3) -> Said:
    """One sentence from straight ahead, while his video shows these, one by one."""
    had = len(t.talker.got(Said))
    t.body.hear(SENTENCE)
    for x in shows:
        await films(t, 5 / len(shows), x)
    await films(t, then, shows[-1])
    await t.until(lambda: len(t.talker.got(Said)) > had)
    return t.talker.got(Said)[-1]


async def two_there(t: Trial) -> None:
    await eyes_open(t)
    t.ears.ends.add(SENTENCE.split()[-1])
    two = AHEAD.faces[0], AT_LEFT
    t.sees[b"two"] = Glance(SIZE, two, None, 0, (face_of(0), face_of(1)))
    t.sees[b"nobody"] = Glance(SIZE, (), None, 0)


def test_who_spoke_and_who_was_there_by_their_faces(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        said = await heard_and_seen(t, b"two")
        assert said.who == Speaker("Marigold", BY_FACE)
        assert [x.label for x in said.there] == ["Tuppence"] and not said.lately
        assert all(t.knows)

    trial(tmp_path, f, faces=learnt_faces(tmp_path))


@pytest.mark.parametrize("voice", [0, 1])
def test_only_a_voice_and_a_face_that_agree_are_both(
    tmp_path: Path, voice: int
) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        t.ears.voice = lambda _: voice_of(1 if voice == 0 else 7)
        said = await heard_and_seen(t, b"two")
        if voice == 0:
            assert said.who.label == "Marigold" and said.who.both
        else:
            assert said.who == Speaker(PERSON, 1.0)
        assert not any(x.both for x in said.there)

    learnt = learnt_faces(tmp_path)
    trial(tmp_path, f, known=knows(tmp_path), faces=learnt)


@pytest.mark.parametrize(
    ("more", "whose", "named"),
    [
        ("because my friend loves when it rains", 1, True),
        ("because my friend loves when it rains", 7, False),
        ("please", 7, True),  # a word is too short to say whose it is
    ],
)
def test_if_somebody_goes_on_all_of_it_has_to_be_them(
    tmp_path: Path, more: str, whose: int, named: bool
) -> None:
    """Or a child could ask for a confidence by finishing their parent's sentence."""

    async def f(t: Trial) -> None:
        await two_there(t)
        t.ears.ends.add(more.split()[-1])
        t.talker.answer = lambda _: []  # or it would be said over him
        late = len(SENTENCE.split()) * 320 / 1000

        def voice(sound: Samples) -> Numbers:  # of whoever says the most of it
            word = round((float(np.median(sound)) * 1000 - 20) / 10)
            return voice_of(whose if t.ears.vocabulary[word] in more.split() else 1)

        t.ears.voice = voice
        t.body.hear(SENTENCE)
        await films(t, late + 1, b"two")
        first = t.talker.got(Said)[-1]
        assert first.who.both and first.who.label == "Marigold"
        t.body.hear(more)
        await films(t, 5, b"two")
        both = t.talker.got(Said)[-1]
        assert both.words == f"{SENTENCE} {more}"
        assert (both.who.label == "Marigold") is named
        assert both.who.both is (whose == 1)

    learnt = learnt_faces(tmp_path)
    trial(tmp_path, f, known=knows(tmp_path), faces=learnt)


def test_whoever_has_gone_was_there_lately_and_isnt_there(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        await heard_and_seen(t, b"two")
        await films(t, 4, b"nobody")
        said = await heard_and_seen(t, b"nobody")
        assert said.who == Speaker(PERSON, 1.0) and not said.there
        assert {x.who.label for x in said.lately} == set(ALL.values())
        assert all(2 < x.ago < 20 for x in said.lately)

    trial(tmp_path, f, faces=learnt_faces(tmp_path))


def test_once_hes_asleep_he_has_forgotten_who_was_there(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        await heard_and_seen(t, b"two")
        t.body.tell(wire.Asleep("timeout"))
        await t.settle(1)
        await t.woken()
        said = await heard_and_seen(t, b"nobody")
        assert not said.there and not said.lately

    trial(tmp_path, f, faces=learnt_faces(tmp_path))


def test_until_faces_are_switched_on_theyre_nobodys(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        said = await heard_and_seen(t, b"two")
        assert said.who == Speaker(PERSON, 1.0) and not said.there and not said.lately
        assert t.knows and not any(t.knows)  # nor is anything made of them

    trial(tmp_path, f)


def test_nor_are_numbers_made_of_them_if_he_knows_no_face(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        await heard_and_seen(t, b"two")
        assert t.knows and not any(t.knows)

    trial(tmp_path, f, faces=Learnt(tmp_path / "none", ALL))


def test_if_the_faces_cant_be_read_he_goes_by_the_voice(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        await two_there(t)
        t.ears.voice = lambda _: voice_of(1)
        said = await heard_and_seen(t, b"two")
        assert said.who.label == "Marigold" and not said.who.both
        assert t.crashes

    learnt = learnt_faces(tmp_path)
    (tmp_path / "faces" / "tuppence.npy").write_bytes(b"junk")
    trial(tmp_path, f, known=knows(tmp_path), faces=learnt)


async def numbered(t: Trial, *whose: int) -> list[Said]:
    """What the mind gets when these say something, one after the other."""
    for n in whose:
        t.ears.voice = lambda _, n=n: voice_of(n)
        had = len(t.talker.got(Said))
        await ask(t, SENTENCE)
        await t.until(lambda had=had: len(t.talker.got(Said)) > had)
        await t.settle(8)
    return t.talker.got(Said)


def test_voices_that_he_hasnt_learnt_have_a_number_for_today(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        said = await numbered(t, 2, 3, 2)
        assert [x.voice and x.voice.number for x in said] == [1, 2, 1]
        # The mind takes any other label for a name.
        assert {x.who for x in said} == {Speaker(PERSON, 1.0)}

    trial(tmp_path, f, today=Today(lambda: START.date()))
    kept = [x.read_bytes() for x in tmp_path.rglob("*") if x.is_file()]
    assert not any(voice_of(n).tobytes() in x for x in kept for n in (2, 3))


def test_whoever_has_a_name_has_no_number(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        said = await numbered(t, 1, 2)
        assert [x.who.label for x in said] == ["Marigold", PERSON]
        assert [x.voice and x.voice.number for x in said] == [None, 1]

    today = Today(lambda: START.date())
    trial(tmp_path, f, known=knows(tmp_path), today=today)


def test_until_theyre_switched_on_nobody_has_a_number(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        assert [x.voice for x in await numbered(t, 2)] == [None]
        assert not t.ears.voices

    trial(tmp_path, f)


def test_when_the_day_is_over_their_voices_are_gone_though_nobody_speaks(
    tmp_path: Path,
) -> None:
    days = [START.date()]
    today = Today(lambda: days[-1])

    async def f(t: Trial) -> None:
        await numbered(t, 2)
        days.append(START.date() + timedelta(days=1))
        await t.settle(2)
        assert not today._each  # pyright: ignore[reportPrivateUsage]

    trial(tmp_path, f, today=today)


def test_if_the_numbering_breaks_he_answers_all_the_same(tmp_path: Path) -> None:
    class Broken(Today):
        def which(self, voices: Sequence[Voice]) -> TodaysVoice | None:
            raise ValueError("no")

    async def f(t: Trial) -> None:
        assert [x.voice for x in await numbered(t, 2)] == [None]
        assert t.crashes

    trial(tmp_path, f, today=Broken(lambda: START.date()))


def test_he_learns_a_voice_and_the_mind_hears_only_the_rest(short: Path) -> None:
    lessons = Lessons(short, ADULTS, lambda: 0, LINES[:3])

    async def f(t: Trial) -> None:
        t.ears.voice = lambda _: voice_of(1)
        t.ears.ends |= {"knee", *(x.split()[-1] for x in LINES[:3])}
        await t.woken()
        lessons.begin("marigold")
        for line in LINES[:3]:
            assert lessons.now().line == line
            t.body.hear(line)
            await t.settle(len(line.split()) * 0.32 + 3)
            if line == LINES[1]:
                t.body.hear("I hurt my knee")
                await t.settle(8)
        assert not lessons.on and learnt(short, "marigold")
        assert not t.talker.got(Said)[0].repeats
        assert [x.words for x in t.talker.got(Said)] == ["I hurt my knee"]

    trial(short, f, lessons=lessons)


def test_a_cry_for_help_with_a_sentence_of_the_lesson_reaches_the_mind(
    short: Path,
) -> None:
    lessons = Lessons(short, ADULTS, lambda: 0, LINES[:3])

    async def f(t: Trial) -> None:
        t.ears.voice = lambda _: voice_of(1)
        t.ears.ends |= {"me", *(x.split()[-1] for x in LINES[:3])}
        await t.woken()
        lessons.begin("marigold")
        t.body.hear(f"{LINES[0]} help me")
        await t.settle(8)
        [said] = t.talker.got(Said)
        assert said.words.endswith("help me") and said.repeats

    trial(short, f, lessons=lessons)


def test_if_the_page_cant_reach_him_hes_as_well_as_ever(tmp_path: Path) -> None:
    far = tmp_path / ("so far down that no socket has room for its name" * 3)

    async def f(t: Trial) -> None:
        assert await told(t, 1.0) == Speaker(PERSON, 1.0)
        assert [type(x) for x in t.crashes] == [OSError]

    trial(tmp_path, f, lessons=Lessons(far, ADULTS, lambda: 0))


def test_a_voice_that_cant_be_kept_is_said_so_and_he_goes_on(short: Path) -> None:
    lessons = Lessons(short, ADULTS, lambda: 0, LINES[:3])
    (short / "voices").write_bytes(b"in the way")

    async def f(t: Trial) -> None:
        t.ears.voice = lambda _: voice_of(1)
        t.ears.ends |= {"knee", *(x.split()[-1] for x in LINES[:3])}
        await t.woken()
        lessons.begin("marigold")
        for line in LINES[:3]:
            t.body.hear(line)
            await t.settle(len(line.split()) * 0.32 + 3)
        assert t.crashes and "couldn't be kept" in lessons.now().why
        t.body.hear("I hurt my knee")
        await t.settle(8)
        assert [x.words for x in t.talker.got(Said)] == ["I hurt my knee"]

    trial(short, f, lessons=lessons)
