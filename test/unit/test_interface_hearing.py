"""When a sentence has ended, what was in it, and what is never kept."""

import threading
from pathlib import Path

import numpy as np
import pytest
from interface_ears import FAINT, WORD, Ears, Listening, quiet, voice_of
from interface_sim import NAMES

from robin.body.wire import RATE
from robin.interface.hearing import (
    BEFORE,
    LONG,
    LONGEST,
    LOOK,
    PART,
    REJOIN,
    STEP,
    UNCLEAR,
    UNFINISHED,
    Names,
    Samples,
)
from robin.interface.hearing_models import ROOM, SHORT, Tokens, roomy
from robin.interface.learnt import Numbers
from robin.interface.whose_voice import ENOUGH

NEAR = 0.07  # s: two steps, and a piece
LOUDEST = np.full(round(WORD * RATE), 0.9, np.float32)  # Speech isn't sure about it
LETTER = np.full(round(0.2 * RATE), FAINT, np.float32)  # too quiet for Speech


@pytest.fixture
def ears() -> Ears:
    return Ears(ends=["fish", "salt", "bed"])


def test_a_sentence_comes_soon_after_its_last_word(ears: Ears) -> None:
    x = Listening(ears)
    assert x.hear(quiet(1), ears.say("cats like fish")) == []
    [said] = x.hear(quiet(2))
    assert said.words == said.heard == "cats like fish"
    assert said.began == pytest.approx(101, abs=NEAR)
    assert said.ended == pytest.approx(101 + 3 * WORD, abs=NEAR)
    assert x.when[0] - said.ended == pytest.approx(LOOK, abs=NEAR)
    assert not said.again and not said.while_speaking and said.direction is None
    assert len(ears.given) == 1  # it isn't asked over and over while it's quiet


def test_words_that_stop_in_the_middle_are_waited_for(ears: Ears) -> None:
    x = Listening(ears)
    [said] = x.hear(ears.say("cats like"), quiet(2))
    assert x.when[0] - said.ended == pytest.approx(UNFINISHED, abs=NEAR)
    assert x.hear(ears.say("cats like"), quiet(1), ears.say("fish")) == []
    assert x.hearing.talking
    [said] = x.hear(quiet(1))
    assert said.words == "cats like fish" and not said.again


def test_if_they_go_on_all_of_it_comes_again(ears: Ears) -> None:
    x = Listening(ears)
    [first] = x.hear(ears.say("we like fish"), quiet(0.8))
    assert not x.hearing.talking
    assert x.hear(ears.say("and salt")) == [] and x.hearing.talking
    [whole] = x.hear(quiet(0.5))
    assert whole.words == "we like fish and salt"
    assert whole.again and whole.began == first.began and whole.ended > first.ended
    [more] = x.hear(ears.say("and bed"), quiet(1))
    assert more.again and more.words == "we like fish and salt and bed"


def test_its_known_when_it_cant_come_again(ears: Ears) -> None:
    """Before that, nothing can be done about it that can't be undone."""
    x = Listening(ears)
    x.hear(ears.say("we like fish"))
    assert not x.hearing.may_go_on
    [said] = x.hear(quiet(REJOIN - 0.1))
    assert x.hearing.may_go_on
    x.hear(quiet(0.2))
    assert not x.hearing.may_go_on
    # Somebody who began just in time isn't known to be talking until a bit later.
    [said] = x.hear(ears.say("we like fish"), quiet(REJOIN - 0.1))
    x.hear(ears.say("and")[: 6 * STEP])
    assert x.now - said.ended > REJOIN and not x.hearing.talking
    assert x.hearing.may_go_on
    [said] = x.hear(ears.say("salt"), quiet(REJOIN - 0.1))
    assert said.again
    x.hear(LOUDEST, LOUDEST, LOUDEST)  # but a noise doesn't hold it open for long
    assert x.hearing.may_go_on
    x.hear(LOUDEST)
    assert not x.hearing.may_go_on


def test_after_a_moment_the_next_sentence_is_another(ears: Ears) -> None:
    x = Listening(ears)
    [_, second] = x.hear(
        ears.say("we like fish"), quiet(REJOIN + 0.1), ears.say("time for bed"),
        quiet(1),
    )  # fmt: skip
    assert second.words == "time for bed" and not second.again
    # And the sound of the first one has gone.
    assert len(ears.given[-1]) / RATE < 3 * WORD + BEFORE + LOOK + NEAR


@pytest.mark.parametrize("level", [0.9, 0.99])  # the second may well be a voice
def test_a_noise_after_a_sentence_doesnt_give_it_again(
    ears: Ears, level: float
) -> None:
    x = Listening(ears)
    noise = np.full(round(0.5 * RATE), level, np.float32)
    assert len(x.hear(ears.say("time for bed"), quiet(0.6), noise, quiet(2))) == 1


def test_the_sound_begins_a_little_before_the_voice(ears: Ears) -> None:
    x = Listening(ears)
    x.hear(quiet(3), ears.say("fish"), quiet(1))
    [sound] = ears.given
    assert np.argmax(sound > 0) / RATE == pytest.approx(0.3, abs=NEAR)


@pytest.mark.parametrize("pause", [0.9, 1.1, 1.19, 1.3, 2])
@pytest.mark.parametrize("first", ["we like fish", "..."])
def test_the_first_letter_is_kept_however_soon_they_speak(
    ears: Ears, pause: float, first: str
) -> None:
    x = Listening(ears)
    x.hear(quiet(1), ears.say(first), quiet(pause), LETTER, ears.say("fish"), quiet(1))
    faint = np.isclose(ears.given[-1], FAINT, atol=0.001).sum() / RATE
    assert faint == pytest.approx(len(LETTER) / RATE, abs=0.01)
    assert x.said[-1].words.split()[-1] == "fish"


def test_nor_after_somebody_who_went_on_and_on(ears: Ears) -> None:
    x = Listening(ears)
    long = ears.say(" ".join(["and"] * round(LONG / WORD + 1)))
    x.hear(long, quiet(0.05), LETTER, ears.say("fish"), quiet(1))
    assert x.said[-1].words == "fish"
    assert np.isclose(ears.given[-1], FAINT, atol=0.001).sum() / RATE > 0.15


def test_nothing_from_before_he_slept_is_kept(ears: Ears) -> None:
    x = Listening(ears)
    x.hear(quiet(1), LETTER)
    x.hearing.forget()
    x.hear(ears.say("fish"), quiet(1))
    assert not np.isclose(ears.given[-1], FAINT, atol=0.001).any()


@pytest.mark.parametrize("before", ["", "cats like fish"])
def test_what_is_said_over_music_is_heard(ears: Ears, before: str) -> None:
    """As a radio would sound to Speech: like a voice, but it's never sure."""
    x = Listening(ears)
    music = np.tile(LOUDEST, 20)
    if before:
        x.hear(ears.say(before))
    x.hear(music)
    assert len(x.said) == bool(before) and not x.hearing.talking
    began, asked = x.now, len(ears.given)
    x.hear(ears.say("time for bed"))
    assert x.hearing.talking
    [said] = x.hear(music)  # it's over, though the music isn't
    assert said.words == "time for bed" and not said.again and not x.hearing.talking
    assert said.began == pytest.approx(began, abs=0.2)
    assert said.ended == pytest.approx(began + 3 * WORD, abs=0.2)
    assert x.when[-1] - said.ended == pytest.approx(LOOK, abs=NEAR)
    [sound] = ears.given[asked:]
    assert np.argmax(sound < 0.5) / RATE <= UNCLEAR + BEFORE + 0.2


def test_music_that_nearly_is_a_voice_is_never_turned_into_text(ears: Ears) -> None:
    x = Listening(ears)
    assert x.hear(np.full(3 * RATE, 0.99, np.float32), quiet(2)) == []
    assert ears.given == [] and not x.hearing.talking


def test_they_may_go_on_over_music_too(ears: Ears) -> None:
    x = Listening(ears)
    music = np.tile(LOUDEST, 2)
    said = x.hear(music, ears.say("we like fish"), music, ears.say("and salt"), music)
    assert [(s.words, s.again) for s in said] == [
        ("we like fish", False),
        ("we like fish and salt", True),
    ]


def test_a_mumbled_beginning_belongs_to_the_sentence(ears: Ears) -> None:
    x = Listening(ears)
    [said] = x.hear(quiet(2), LOUDEST, quiet(0.1), ears.say("time for bed"), quiet(1))
    assert said.words == "time for bed"
    assert np.isclose(ears.given[-1], 0.9, atol=0.001).sum() / RATE > WORD - NEAR


def test_a_word_by_itself_is_enough(ears: Ears) -> None:
    x = Listening(ears)
    [said] = x.hear(quiet(1), ears.say("fish")[: 6 * STEP], quiet(1))
    assert said.words == "fish"


def test_what_isnt_clearly_a_voice_is_never_turned_into_text(ears: Ears) -> None:
    x = Listening(ears)
    hum = np.full(RATE, FAINT, np.float32)
    click = ears.say("fish")[: 2 * STEP]
    assert x.hear(LOUDEST, quiet(2), hum, quiet(2), click, quiet(2)) == []
    assert ears.given == []


def test_a_voice_with_no_words_in_it_is_nothing(ears: Ears) -> None:
    x = Listening(ears)
    ears.say("fish")
    ears.vocabulary = ["..."]
    assert x.hear(np.full(RATE, 0.02, np.float32), quiet(2)) == []
    assert len(ears.given) == 1 and not x.hearing.talking


def test_somebody_who_goes_on_and_on(ears: Ears) -> None:
    x = Listening(ears)
    long = ears.say(" ".join(["and"] * round(LONG / WORD + 1)))
    [said] = x.hear(long, quiet(0.5))  # though it could go on
    assert x.when[0] - said.ended == pytest.approx(LOOK, abs=NEAR)
    [after] = x.hear(ears.say("fish"), quiet(1))
    assert after.words == "fish" and not after.again  # or it'd never be short again
    longer = ears.say(" ".join(["and"] * round(LONGEST / WORD + 3)))
    [said] = x.hear(quiet(2), longer)
    assert said.ended - said.began == pytest.approx(LONGEST, abs=NEAR)


def test_what_the_chip_and_the_pi_said_goes_with_it(ears: Ears) -> None:
    x = Listening(ears)
    x.hear(quiet(1), direction=-80, while_speaking=True)  # nobody is speaking
    x.hear(ears.say("cats"), direction=10)
    x.hear(quiet(1), direction=-80)  # nor in the pauses
    x.hear(ears.say("like like"), direction=14)
    x.hear(ears.say("cats"))
    x.hear(ears.say("fish"), direction=90)
    x.hear(quiet(0.04))  # a step can lie across two pieces
    [said] = x.hear(quiet(2), direction=-80, while_speaking=True)
    assert said.direction == 14 and not said.while_speaking
    x.hear(ears.say("cats like"), while_speaking=True)
    [said] = x.hear(ears.say("fish"), quiet(1))
    assert said.while_speaking and said.direction is None


def test_only_the_last_part_says_where_they_are(ears: Ears) -> None:
    x = Listening(ears)
    [first] = x.hear(ears.say("cats like cats fish"), quiet(0.8), direction=-60)
    assert first.direction == -60
    [whole] = x.hear(ears.say("cats fish"), quiet(1), direction=30)
    assert whole.again and whole.direction == 30


def test_where_it_comes_from_while_he_speaks_may_be_his_loudspeaker(ears: Ears) -> None:
    x = Listening(ears)
    x.hear(ears.say("like cats like"), direction=0, while_speaking=True)
    [said] = x.hear(ears.say("fish"), quiet(1), direction=50)
    assert said.direction == 50 and said.over_him
    x.hear(quiet(3))
    x.hear(ears.say("cats"), direction=50)
    x.hear(ears.say("like"), direction=0, while_speaking=True)
    [said] = x.hear(ears.say("fish"), quiet(1), direction=50)
    assert said.while_speaking and not said.over_him  # he wasn't when it began


def test_sound_that_never_came_is_quiet(ears: Ears) -> None:
    x = Listening(ears)
    x.hear(ears.say("cats like"))
    ended = x.now
    x.now += 60
    [said] = x.hear(quiet(0.02))
    assert said.words == "cats like" and said.ended == pytest.approx(ended, abs=NEAR)
    [said] = x.hear(ears.say("fish"), quiet(1))
    assert said.words == "fish" and said.began == pytest.approx(ended + 60, abs=NEAR)


@pytest.mark.parametrize("over", [0.0, 0.01, 0.02, 0.03])
def test_a_gap_doesnt_make_the_last_word_later(ears: Ears, over: float) -> None:
    """A piece is 320 samples and a step 512, so there's nearly always some left over,
    and the gap completes the step that it's in."""
    x = Listening(ears)
    x.hear(ears.say("cats like"), ears.say("like")[: round(over * RATE)])
    ended = x.now
    x.now += 60
    said = x.hear(quiet(0.02))
    assert [s.words for s in said] == ["cats like"]
    assert said[0].ended == pytest.approx(ended, abs=0.04)
    x.hear(ears.say("cats"))
    x.now += 0.6  # a shorter one, in the middle of a sentence
    [said] = x.hear(ears.say("and fish"), quiet(1))
    assert said.words == "cats and fish"
    assert said.began == pytest.approx(ended + 60, abs=NEAR)
    assert said.ended == pytest.approx(ended + 60.62 + 3 * WORD, abs=NEAR)


def test_when_the_pi_starts_again_the_half_sentence_is_dropped(ears: Ears) -> None:
    x = Listening(ears)
    x.hear(ears.say("cats like"))
    x.now = 3
    [said] = x.hear(ears.say("fish"), quiet(1))
    assert said.words == "fish" and 0 < said.began < 4


@pytest.mark.parametrize("pause", [0.0, 0.5])
def test_forgetting_drops_all_of_it(ears: Ears, pause: float) -> None:
    x = Listening(ears)
    x.hear(ears.say("salt fish"), quiet(pause))
    before = ears.forgot
    x.hearing.forget()
    assert not x.hearing.talking and ears.forgot == before + 1
    x.now += 500
    [said] = x.hear(ears.say("time for bed"), quiet(1))
    assert said.words == "time for bed" and not said.again


@pytest.mark.parametrize("piece", [0.007, 0.02, 0.3, 10])
def test_pieces_may_be_any_length(ears: Ears, piece: float) -> None:
    x = Listening(ears)
    said = x.hear(
        ears.say("we like fish"), quiet(2), ears.say("time for bed"), quiet(2),
        piece=piece,
    )  # fmt: skip
    assert [s.words for s in said] == ["we like fish", "time for bed"]
    assert said[1].began == pytest.approx(100 + 3 * WORD + 2, abs=NEAR)


# ---- names ----


def test_near_misses_become_names_and_what_was_heard_is_kept(ears: Ears) -> None:
    ears.ends.add("gold")
    x = Listening(ears, NAMES)
    [said] = x.hear(ears.say("where is mary gold"), quiet(1))
    assert said.words == "where is Marigold" and said.heard == "where is mary gold"


@pytest.mark.parametrize(
    ("heard", "right"),
    [
        ("Is Mary  Gold at home?", "Is Marigold at home?"),
        ("Two pence, come here.", "Tuppence, come here."),
        ("It's harry gold's hat.", "It's Marigold's hat."),
        ("Burton and Burtons.", "Bertram and Burtons."),
        ("Rosemary gold leaf", "Rosemary gold leaf"),
        ("", ""),
    ],
)
def test_only_whole_words_are_put_right(heard: str, right: str) -> None:
    assert Names(NAMES).right(heard) == right


def test_with_nobody_in_the_file_words_stay_as_they_are() -> None:
    assert Names([]).right("Mary Gold") == "Mary Gold"


# ---- words into numbers, for the model that knows where a sentence may end ----


class Doubting(Ears):
    """Each sound is as loud as Speech is sure of it, and it's always the same word."""

    def speech(self, step: Samples) -> float:
        return float(np.median(step))

    def text(self, sound: Samples) -> str:
        return "stop"


@pytest.mark.parametrize(
    ("middle", "a_word"),
    [([0.99] * 7, True), ([0.92] * 9, False), ([0.99] * 3, False)],
    ids=["stop", "music", "a knock"],
)
def test_a_short_word_isnt_lost_for_its_doubtful_ends(
    middle: list[float], a_word: bool
) -> None:
    """With them the whole of it is less than SURE, as a real "stop" was."""
    x = Listening(Doubting(ends=["stop"]))
    steps = [0.65, *middle, 0.75] + [0.45] * (len(middle) > 3)
    sound = np.repeat(np.array(steps, np.float32), STEP)
    assert [u.words for u in x.hear(sound, quiet(2))] == ["stop"] * a_word


def test_a_short_sound_gets_quiet_around_it_and_a_long_one_doesnt() -> None:
    word = np.full(round(0.5 * RATE), 0.3, np.float32)
    more = roomy(word)
    began = round(ROOM[0] * RATE)
    assert np.flatnonzero(more)[0] == began and more.dtype == np.float32
    assert np.array_equal(more[began : began + len(word)], word)
    assert len(more) / RATE == pytest.approx(0.5 + sum(ROOM))
    long = np.full(round(SHORT * RATE), 0.3, np.float32)
    assert roomy(long) is long


def test_words_are_cut_up_as_the_model_was_taught(tmp_path: Path) -> None:
    path = tmp_path / "tokens.json"
    path.write_text(
        '{"model": {"vocab": {"a": 0, "b": 1, "c": 2, "ab": 3, "abc": 4, "\\u0120": 5,'
        ' "\\u0120a": 6, "1": 7, "2": 8, "\'s": 9, "\'": 10, "s": 11, "\\u00c3": 12,'
        ' "\\u00a9": 13, "\\u010a": 14},'
        ' "merges": ["a b", "ab c", "\\u0120 a", "\' s"]}, "added_tokens": []}',
        encoding="utf-8",
    )
    of = Tokens(path).of
    assert of("abc ab") == [4, 5, 3]  # the pairs are joined in the order of the list
    assert of("a a 12") == [
        0,
        6,
        5,
        7,
        8,
    ]  # each digit is by itself, and so is its space
    assert of("ab's\n") == [3, 9, 14]
    assert of("é") == [12, 13]


# ---- whose voice it is: for whose_voice.py ----


SIX = "cats and cats and cats like fish"  # words: long enough to go by


def test_no_numbers_are_made_of_a_voice_that_nobody_will_compare(ears: Ears) -> None:
    x = Listening(ears)
    [said] = x.hear(ears.say("cats like fish"), quiet(2))
    assert said.voices == () and not ears.voices


def test_a_long_sentence_is_compared_part_by_part(ears: Ears) -> None:
    """Somebody else may have said the end of it."""
    x = Listening(ears)
    x.hearing.compares = True
    [said] = x.hear(quiet(1), ears.say("cats like " * 15 + "fish"), quiet(2))
    seconds = [v.seconds for v in said.voices]
    assert len(seconds) == 3 and min(seconds) >= ENOUGH
    assert sum(seconds) == pytest.approx(31 * WORD, abs=NEAR)
    # And not the quiet round it, but for what's left of a step.
    assert sum((v == 0).sum() for v in ears.voices) < 2 * STEP
    [said] = x.hear(ears.say("cats like " * 40 + "fish"), quiet(2))
    assert max(v.seconds for v in said.voices) < PART + ENOUGH


def test_its_compared_while_hes_still_waiting_to_see_if_that_was_all(
    ears: Ears,
) -> None:
    """Or there'd be a silence before each answer."""
    begun = threading.Event()

    def voice(_: Samples) -> Numbers:
        begun.set()
        return voice_of(1)

    ears.voice = voice
    x = Listening(ears)
    x.hearing.compares = True
    assert not x.hear(ears.say(SIX), quiet(LOOK / 2))
    assert begun.wait(5)
    [said] = x.hear(quiet(2))
    assert len(said.voices) == len(ears.voices) == 1  # and not once more


def test_whoever_talks_for_long_is_compared_while_they_talk(ears: Ears) -> None:
    x = Listening(ears)
    x.hearing.compares = True
    assert not x.hear(ears.say("cats like " * 15))
    [said] = x.hear(ears.say("fish"), quiet(2))
    assert len(said.voices) == len(ears.voices) == 3


def test_what_was_said_over_him_isnt_compared(ears: Ears) -> None:
    """His own voice may be in it."""
    x = Listening(ears)
    x.hearing.compares = True
    x.hear(ears.say("cats like"), while_speaking=True)
    [said] = x.hear(ears.say("cats like salt"), quiet(2))
    assert said.words == "cats like cats like salt"
    assert sum(v.seconds for v in said.voices) == pytest.approx(3 * WORD, abs=NEAR)
    assert said.mixed  # a child may have begun it
    [said] = x.hear(quiet(2), ears.say("fish"), quiet(1), while_speaking=True)
    assert said.voices == ()


@pytest.mark.parametrize("more", [(SIX,), (SIX, SIX), (SIX, "fish"), ("fish", SIX)])
def test_whoever_goes_on_after_a_pause_is_compared_by_themselves(
    ears: Ears, more: tuple[str, ...]
) -> None:
    """It may be somebody else. If it's only a word, nobody can tell."""
    x = Listening(ears)
    x.hearing.compares = True
    said = x.hear(ears.say(SIX), quiet(1))
    assert not said[-1].mixed and len(said[-1].voices) == 1
    for words in more:
        said = x.hear(ears.say(words), quiet(1))
    assert said[-1].again and said[-1].words == " ".join([SIX, *more])
    assert said[-1].mixed is ("fish" in more)
    assert len(said[-1].voices) == 1 + more.count(SIX)
    assert min(v.seconds for v in said[-1].voices) >= ENOUGH
