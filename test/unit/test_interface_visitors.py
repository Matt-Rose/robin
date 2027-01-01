"""The visitors whom he has learnt: robin.interface.visitors, and a whole lesson of one
with a pretend body."""

import tempfile
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import numpy as np
import pytest
from clockwork import START
from interface_ears import voice_of
from interface_senses import Trial, trial
from test_interface_senses import JOINTS, SIZE, films

from robin.between import (
    PERSON,
    Gone,
    Heard,
    How,
    LessonOver,
    Said,
    Speaker,
    Spoken,
    Standing,
    Visitor,
)
from robin.body import wire
from robin.interface.faces import Look
from robin.interface.faces_models import Box
from robin.interface.glance import Glance
from robin.interface.learnt import Numbers, Several
from robin.interface.lessons import Lessons, Now
from robin.interface.repeating import LINES, OPEN, THANKS
from robin.interface.say import Unsigned
from robin.interface.todays_voices import Today
from robin.interface.visitors import FOLDER, Kept
from robin.interface.whose_voice import (
    MODEL,
    Shelf,
    file as voice_file_of,
    learnt as voice_file,
    place as voice_folder,
)

FERN = Visitor(8_123_456_789_012_345_678, "Fern", Standing.TODAY)
BIRCH = Visitor(17, "Birch", Standing.YES, child=False)
VOICE, FACE = voice_of(1)[None], np.eye(512, dtype=np.float32)[:1]


def files(record: Path) -> list[Path]:
    return [x for x in (record / FOLDER).rglob("*") if x.is_file()]


# ---- what's kept ----


def test_he_knows_whoever_hes_told_of_and_nobody_else(tmp_path: Path) -> None:
    kept = Kept(tmp_path)
    kept.may_know([FERN, BIRCH])
    for x in (FERN, BIRCH):
        kept.keep(x.number, VOICE, FACE)
    assert kept.voices.likes(VOICE[0]).keys() == {"Fern", "Birch"}
    assert kept.faces.likes(FACE[0]).keys() == {"Fern", "Birch"}
    kept.may_know([BIRCH])
    assert kept.voices.likes(VOICE[0]).keys() == {"Birch"}
    assert {x.stem for x in files(tmp_path)} == {"17"} and len(files(tmp_path)) == 2


def test_whoever_goes_is_gone_from_an_older_models_folder_too(tmp_path: Path) -> None:
    kept = Kept(tmp_path)
    kept.may_know([FERN, BIRCH])
    for x in (FERN, BIRCH):
        kept.keep(x.number, VOICE, FACE)
    (tmp_path / FOLDER / MODEL).rename(tmp_path / FOLDER / "another")
    kept.may_know([BIRCH])
    assert {x.stem for x in files(tmp_path)} == {"17"} and len(files(tmp_path)) == 2
    kept.forget(17)
    assert files(tmp_path) == []


def test_before_hes_told_he_knows_nobody_and_deletes_nothing(tmp_path: Path) -> None:
    kept = Kept(tmp_path)
    kept.may_know([BIRCH])
    kept.keep(17, VOICE, FACE)
    again = Kept(tmp_path)
    assert again.voices.empty and again.faces.empty and not again.given(17)
    assert len(files(tmp_path)) == 2
    with pytest.raises(KeyError):
        again.keep(17, VOICE, FACE)


def test_whoever_waits_for_a_yes_is_kept_and_not_known(tmp_path: Path) -> None:
    kept = Kept(tmp_path)
    kept.may_know([FERN])
    kept.keep(FERN.number, VOICE, FACE)
    kept.may_know([Visitor(FERN.number, "Fern", Standing.WAITS)])
    assert kept.voices.empty and kept.faces.empty and len(files(tmp_path)) == 2
    kept.may_know([Visitor(FERN.number, "Fern", Standing.YES)])
    assert not kept.voices.empty and kept.children == {"Fern"}


def test_nothing_serious_goes_by_them_before_an_adult_has_said_so(
    tmp_path: Path,
) -> None:
    kept = Kept(tmp_path)
    kept.may_know([FERN, BIRCH])
    assert kept.unsaid == {"Fern"} and kept.children == {"Fern"}


def test_the_files_say_nothing_of_who_it_is_and_are_their_owners(
    tmp_path: Path,
) -> None:
    kept = Kept(tmp_path)
    kept.may_know([FERN])
    kept.keep(FERN.number, VOICE, FACE)
    for x in files(tmp_path):
        assert x.stem == str(FERN.number) and x.stat().st_mode & 0o77 == 0
        assert x.parent.stat().st_mode & 0o77 == 0
        assert b"Fern" not in x.read_bytes()
    assert (tmp_path / FOLDER).stat().st_mode & 0o77 == 0


def test_if_one_of_the_two_cant_be_kept_neither_is(tmp_path: Path) -> None:
    kept = Kept(tmp_path)
    kept.may_know([FERN])
    kept.keep(FERN.number, VOICE, FACE)
    face = next(x for x in files(tmp_path) if MODEL not in str(x))
    face.unlink()
    face.parent.rmdir()
    face.parent.touch()  # a file, where the folder should be
    with pytest.raises(OSError):
        kept.keep(FERN.number, VOICE, FACE)
    assert kept.voices.empty and files(tmp_path) == [face.parent]


# ---- a whole lesson ----


class Pupil:
    """Says each sentence after him, once he has said all of it."""

    def __init__(self, t: Trial, voice: Callable[[int], Numbers]) -> None:
        self.t, self.voice, self.said, self.had = t, voice, 0, 0
        self.instead: dict[int, str] = {}  # of the sentence with that number
        t.talker.answer = lambda _: []
        t.ears.ends |= {x.split()[-1] for x in LINES}

    def listen(self) -> None:
        asked, mouth = self.t.voice.asked, self.t.talker.mouth
        if len(asked) > self.had and not self.t.body.mouth.busy and not mouth.busy:
            self.had = len(asked)
            if asked[-1] in LINES:
                n, self.said = self.said, self.said + 1
                self.t.ears.voice = lambda _: self.voice(n)
                self.t.ears.vocabulary.clear()  # it has room for 48 words
                self.t.body.hear(self.instead.get(n, asked[-1]))

    async def until_over(self, most: float = 250) -> How:
        began = self.t.loop.time()
        while not (over := self.t.talker.got(LessonOver)):
            self.t.alive()
            assert self.t.loop.time() - began < most, self.t.heard()
            self.listen()
            await self.t.settle(0.1)
        assert len(over) == 1 and over[0].number == FERN.number
        return over[0].how


def visited(
    folder: Path,
    f: Callable[[Trial, Kept], Awaitable[None]],
    give: bool = True,
    asks: bool = True,  # does the mind ask him to stay awake?
    adults: dict[str, str] | None = None,  # whose voices he has learnt
) -> None:
    kept = Kept(folder)

    async def begin(t: Trial) -> None:
        if give:
            t.senses.may_know([FERN])
        t.talker.forgets = not asks
        await t.woken()
        await f(t, kept)

    known = Shelf(folder, adults or {}, lambda: kept.voices)
    faces = Several(lambda: kept.faces)
    today = Today(lambda: START.date())
    trial(folder, begin, known=known, faces=faces, visitors=kept, today=today)


def test_he_learns_a_visitor_and_then_knows_their_voice(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        assert t.senses.learn(FERN.number)
        assert await Pupil(t, lambda _: voice_of(1)).until_over() is How.DONE
        assert t.heard()[: len(LINES) + 1] == [OPEN, *LINES]
        assert not t.talker.got(Said)  # the mind has nothing to do with it
        assert not t.talker.got(Spoken)
        assert not t.talker.got(Gone)  # he stayed awake, though nobody asked him to
        assert len(files(tmp_path)) == 1  # he never saw them
        t.ears.ends.add("wall")
        t.body.hear("what do you know about the snails in our garden wall")
        await t.until(lambda: t.talker.got(Said))
        who = t.talker.got(Said)[0].who
        assert who.label == "Fern" and not who.both

    visited(tmp_path, f)


async def says_yes(t: Trial, voice: Numbers) -> int:
    """The number of whoever did."""
    t.talker.answer = lambda _: []
    t.ears.ends.add("please")
    t.ears.voice = lambda _: voice
    t.body.hear("yes please do that because I come here every week please")
    await t.until(lambda: t.talker.got(Said))
    which = t.talker.got(Said)[-1].voice
    assert which is not None
    return which.number


@pytest.mark.parametrize(
    "says, how", [(voice_of(1, 0.9), How.DONE), (voice_of(2), How.MIXED)]
)
def test_only_whoever_said_yes_can_teach_him_their_voice(
    tmp_path: Path, says: Numbers, how: How
) -> None:
    """A keen grandchild beside her would do, and he'd call the child by her name."""

    async def f(t: Trial, kept: Kept) -> None:
        yes = await says_yes(t, voice_of(1))
        assert not t.senses.learn(FERN.number, yes + 1)  # nobody has that one
        assert t.senses.learn(FERN.number, yes)
        assert await Pupil(t, lambda _: says).until_over() is how
        assert bool(files(tmp_path)) == (how is How.DONE)

    visited(tmp_path, f)


def test_nobody_of_the_household_is_learnt_as_a_visitor(tmp_path: Path) -> None:
    voice_folder(tmp_path).mkdir(parents=True)
    np.save(voice_file_of(tmp_path, "marigold"), voice_of(2)[None])

    async def f(t: Trial, kept: Kept) -> None:
        assert t.senses.learn(FERN.number)
        assert await Pupil(t, lambda _: voice_of(2, 0.9)).until_over() is How.MIXED
        assert files(tmp_path) == []

    visited(tmp_path, f, adults={"marigold": "Marigold"})


def test_a_visitor_whom_he_knows_can_be_taught_again(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        kept.keep(FERN.number, VOICE, None)
        assert t.senses.learn(FERN.number)
        assert await Pupil(t, lambda _: voice_of(1)).until_over() is How.DONE

    visited(tmp_path, f)


def test_he_stays_awake_for_it(tmp_path: Path) -> None:
    """Nobody says anything to his mind meanwhile, so it may think that it's over."""

    async def f(t: Trial, kept: Kept) -> None:
        t.senses.learn(FERN.number)
        before = len(t.body.told(wire.Stay))
        assert await Pupil(t, lambda _: voice_of(1)).until_over() is How.DONE
        assert len(t.body.told(wire.Stay)) >= before + 3

    visited(tmp_path, f, asks=False)


def test_he_only_learns_somebody_whom_the_mind_has_told_of(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        assert not t.senses.learn(FERN.number)
        t.senses.may_know([FERN])
        assert t.senses.learn(FERN.number)
        assert not t.senses.learn(FERN.number)  # one at a time

    visited(tmp_path, f, give=False)


def test_whoever_says_something_else_is_heard(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        t.senses.learn(FERN.number)
        pupil = Pupil(t, lambda _: voice_of(1))
        t.ears.ends.add("sick")
        pupil.instead[2] = "I feel sick"
        assert await pupil.until_over() is How.DONE
        assert [x.words for x in t.talker.got(Said)] == ["I feel sick"]

    visited(tmp_path, f)


def test_hes_silent_at_once_if_somebody_says_something_else(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        t.talker.answer = lambda _: []
        t.ears.ends.add("ouch")
        t.senses.learn(FERN.number)
        await t.until(lambda: t.body.spoke)
        t.body.hear("ouch")
        await t.until(lambda: t.talker.got(Said), 2)
        assert t.body.told(wire.Hush)

    visited(tmp_path, f)


def test_the_mind_can_say_something_in_the_middle(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        t.senses.learn(FERN.number)
        pupil = Pupil(t, lambda _: voice_of(1))
        await t.until(lambda: len(t.body.spoke) == 2)
        t.talker.say("Dinner is ready.")
        await t.until(lambda: "Dinner is ready." in t.heard(), 5)
        assert LINES[0] not in t.heard()  # that was broken off
        assert await pupil.until_over() is How.DONE

    visited(tmp_path, f)


def test_of_two_sentences_in_a_row_neither_is_lost(tmp_path: Path) -> None:
    """The second comes before his body has said that it stopped for the first."""

    async def f(t: Trial, kept: Kept) -> None:
        t.senses.learn(FERN.number)
        await t.until(lambda: len(t.body.spoke) == 2)
        t.talker.say("Are you hurt?")
        t.talker.say("I'm telling a grown-up now.")
        t.senses.learn_no_more()
        await t.settle(10)
        assert t.heard()[-2:] == ["Are you hurt?", "I'm telling a grown-up now."]
        assert [x for _, x in t.talker.spoken] == [Heard.WHOLE, Heard.WHOLE]

    visited(tmp_path, f)


def test_nor_is_one_that_waits_when_somebody_speaks_again(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        t.talker.answer = lambda _: []
        t.ears.ends.add("ouch")
        t.senses.learn(FERN.number)
        await t.until(lambda: len(t.body.spoke) == 2)
        t.body.answers = False  # he never says that he has stopped
        t.talker.say("Are you hurt?")
        t.body.hear("ouch")
        await t.until(lambda: "Are you hurt?" in t.heard(), 10)
        await t.until(lambda: t.talker.got(Said), 10)

    visited(tmp_path, f)


@pytest.mark.parametrize("how", ["told", "asleep", "not in the list", "goodbye"])
def test_when_its_stopped_nothing_is_kept(tmp_path: Path, how: str) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        t.senses.learn(FERN.number)
        pupil = Pupil(t, lambda _: voice_of(1))
        while pupil.said < 4:
            pupil.listen()
            await t.settle(0.1)
        match how:
            case "told":
                t.senses.learn_no_more()
            case "asleep":
                t.body.tell(wire.Asleep("timeout"))
            case "goodbye":
                t.senses.stays(False)
            case _:
                t.senses.may_know([])
        # At once, and not only because he falls asleep a little later.
        await t.settle(1 if how == "asleep" else 0.01)
        assert [x.how for x in t.talker.got(LessonOver)] == [How.STOPPED]
        had = len(t.heard())
        await t.settle(20)
        assert len(t.heard()) == had and not files(tmp_path)

    visited(tmp_path, f)


def test_two_who_take_turns_are_told_apart(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        t.senses.learn(FERN.number)
        pupil = Pupil(t, lambda n: voice_of(1 + n % 2))
        assert await pupil.until_over() is How.MIXED
        assert not files(tmp_path)

    visited(tmp_path, f)


def test_if_it_cant_be_kept_he_says_so_and_goes_on(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        (tmp_path / FOLDER).touch()  # a file, where the folder should be
        t.senses.learn(FERN.number)
        pupil = Pupil(t, lambda _: voice_of(1))
        assert await pupil.until_over() is How.COULDNT
        assert t.crashes

    visited(tmp_path, f)


def test_only_the_fixed_sentences_can_be_said_unsigned(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        for words in (f"{LINES[0]} Fern", "Hello", ""):
            with pytest.raises(Unsigned):
                t.talker.mouth.teach(words, lambda _: None)

    trial(tmp_path, f)


def test_without_visitors_he_learns_nobody(tmp_path: Path) -> None:
    async def f(t: Trial) -> None:
        t.senses.may_know([FERN])
        await t.woken()
        assert not t.senses.learn(FERN.number)

    trial(tmp_path, f)


async def looks_at_him(t: Trial, sways: bool, beside: bool = False) -> bytes:
    """A whole lesson, with a face in front of him, and perhaps another beside it. His
    last picture of it."""
    t.body.direction = 0
    t.body.tell(wire.Pose(t.body.clock(), (0, 0, 0), JOINTS, True, False))
    t.senses.learn(FERN.number)
    pupil = Pupil(t, lambda _: voice_of(1))
    face = np.eye(512, dtype=np.float32)[3]
    jpeg = b""
    for n in range(1000):
        if t.talker.got(LessonOver):
            break
        pupil.listen()
        jpeg = str(n).encode()
        box = Box(900 + 30 * (n % 2) * sways, 480, 100, 100)
        other = Box(300 + 30 * (n % 2), 480, 100, 100)
        each = (box, other) if beside else (box,)
        looks = Look(face, 22), Look(np.roll(face, 1), 22)
        t.sees[jpeg] = Glance(SIZE, each, None, 0, looks[: len(each)])
        await films(t, 0.3, jpeg)
    assert t.talker.got(LessonOver)[0].how is How.DONE
    return jpeg


def test_a_photo_of_somebody_isnt_learnt(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        await looks_at_him(t, sways=False)
        assert len(files(tmp_path)) == 1  # their voice

    visited(tmp_path, f)


def test_with_two_people_there_neither_face_is_learnt(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        await looks_at_him(t, sways=True, beside=True)
        assert len(files(tmp_path)) == 1

    visited(tmp_path, f)


def test_their_face_is_learnt_and_an_adults_yes_makes_it_both(tmp_path: Path) -> None:
    async def f(t: Trial, kept: Kept) -> None:
        jpeg = await looks_at_him(t, sways=True)
        assert len(files(tmp_path)) == 2
        t.ears.vocabulary.clear()
        t.ears.ends.add("wall")

        async def who() -> Speaker:
            had = len(t.talker.got(Said))
            t.body.hear("what do you know about the snails in our garden wall")
            await films(t, 8, jpeg)
            assert len(t.talker.got(Said)) == had + 1
            return t.talker.got(Said)[-1].who

        before = await who()
        assert before.label == "Fern" and not before.both
        t.senses.may_know([Visitor(FERN.number, "Fern", Standing.YES)])
        assert (await who()).both
        t.senses.may_know([])
        assert await who() == Speaker(PERSON, 1.0)

    visited(tmp_path, f)


# ---- an adult of the household, who began it on their page ----

ADULTS = {"marigold": "Marigold"}


@pytest.fixture
def short() -> Iterator[Path]:
    """A socket's path may only have 104 letters."""
    with tempfile.TemporaryDirectory(dir="/tmp") as folder:
        yield Path(folder)


def taught(folder: Path, f: Callable[[Trial, Lessons, Pupil], Awaitable[None]]) -> None:
    lessons = Lessons(folder, ADULTS, lambda: 0)

    async def begin(t: Trial) -> None:
        await f(t, lessons, Pupil(t, lambda _: voice_of(1)))

    trial(folder, begin, lessons=lessons, known=Shelf(folder, ADULTS))


async def while_on(t: Trial, lessons: Lessons, pupil: Pupil) -> list[int]:
    """Until it's over. How many he had, as the page showed it."""
    shown: list[int] = []
    for _ in range(3000):
        if not lessons.on:
            break
        pupil.listen()
        shown.append(lessons.now().done)
        await t.settle(0.1)
    await t.settle(3)
    return shown


def test_an_adult_can_say_it_after_him_too(short: Path) -> None:
    async def f(t: Trial, lessons: Lessons, pupil: Pupil) -> None:
        lessons.begin("marigold", aloud=True)
        await t.settle(5)
        assert not t.body.spoke  # nobody has called him yet
        await t.woken()
        shown = await while_on(t, lessons, pupil)
        assert t.heard() == [OPEN, *LINES, THANKS]
        assert {*shown} == {*range(len(LINES))} and shown == sorted(shown)
        assert voice_file(short, "marigold") and lessons.now() == Now()
        assert not t.talker.got(LessonOver) and not t.talker.got(Said)

    taught(short, f)


def test_its_stopped_from_the_page(short: Path) -> None:
    async def f(t: Trial, lessons: Lessons, pupil: Pupil) -> None:
        lessons.begin("marigold", aloud=True)
        await t.woken()
        while pupil.said < 3:
            pupil.listen()
            await t.settle(0.1)
        lessons.stop("marigold")
        await t.settle(1)
        had = len(t.heard())
        await t.settle(20)
        assert len(t.heard()) == had and THANKS not in t.heard()
        assert not voice_file(short, "marigold") and lessons.now() == Now()
        assert not t.talker.got(LessonOver)

    taught(short, f)


def test_if_he_falls_asleep_the_page_says_that_it_was_stopped(short: Path) -> None:
    async def f(t: Trial, lessons: Lessons, pupil: Pupil) -> None:
        lessons.begin("marigold", aloud=True)
        await t.woken()
        await t.until(lambda: len(t.body.spoke) > 1)
        t.body.tell(wire.Asleep("timeout"))
        await while_on(t, lessons, pupil)
        assert lessons.now().over and "stopped" in lessons.now().why

    taught(short, f)


def test_if_it_cant_be_kept_the_page_says_so(short: Path) -> None:
    async def f(t: Trial, lessons: Lessons, pupil: Pupil) -> None:
        (short / "voices").touch()  # a file, where the folder should be
        lessons.begin("marigold", aloud=True)
        await t.woken()
        await while_on(t, lessons, pupil)
        assert "couldn't be kept" in lessons.now().why and t.crashes
        assert THANKS not in t.heard()

    taught(short, f)


def test_while_an_adult_is_learnt_no_visitor_is(short: Path) -> None:
    kept, lessons = Kept(short), Lessons(short, ADULTS, lambda: 0)

    async def f(t: Trial) -> None:
        t.senses.may_know([FERN])
        await t.woken()
        lessons.begin("marigold", aloud=True)
        assert not t.senses.learn(FERN.number)

    trial(short, f, lessons=lessons, visitors=kept)
