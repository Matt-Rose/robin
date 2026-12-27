"""His voice with its real model, heard by his real ears. Skipped wherever their files
aren't. `pixi run interface-voices --try` is the proper trial. This finds a break."""

import json
from pathlib import Path

import numpy as np
import pytest

from robin.body.wire import VOICE_RATE
from robin.interface.hearing import MODELS
from robin.interface.kokoro import FRAME, RATE, Kokoro, voice
from robin.interface.sounds import PAUSES, SOUNDS
from robin.interface.trials.hear import read, same
from robin.interface.trials.voices import loudness, sentences, timed, write
from robin.interface.voice import HIS, VOICE, VOICES, Voice
from robin.interface.voice_models import KokoroVoice, load_sounds, load_voice

HERE = VOICE.expanduser()
pytestmark = pytest.mark.skipif(
    not all((x.expanduser() / y).exists() for x, y in (
        (VOICE, "kokoro-v1_0.pth"), (MODELS, "encoder.int8.onnx")
    )),
    reason="needs pixi run interface-fetch",
)  # fmt: skip


@pytest.fixture(scope="module")
def model() -> Kokoro:
    return Kokoro(HERE)


@pytest.fixture(scope="module")
def he(model: Kokoro) -> Voice:
    return load_voice(HIS, load_sounds(sentences().names), model=model)


def test_he_is_heard_to_say_it(he: Voice, tmp_path: Path) -> None:
    from robin.interface.hearing_models import Text

    listen = Text(MODELS.expanduser(), list(sentences().names))
    path = tmp_path / "one.wav"
    for words in (
        "Marigold planted the tallest sunflower in the street.",
        "Ask a grown-up to help you with the scissors.",
        "Would you like to tell Marigold about it, or shall we sit here for a while?",
    ):
        write(path, timed(he, words)[1])
        assert same(listen(read(path)), words)


def test_the_model_knows_every_sound_that_can_be_asked_of_it(model: Kokoro) -> None:
    """So a sentence can't stop in the middle."""
    assert SOUNDS | set(PAUSES) | {" "} <= set(model.sounds)


def test_a_word_that_no_dictionary_has_is_guessed_and_said(he: Voice) -> None:
    without, with_it = he.say("Shall I ask?"), he.say("Shall I ask Floomwick?")
    assert (without.guessed, with_it.guessed) == ((), ("Floomwick",))
    short, long = (len(b"".join(x.pieces)) for x in (without, with_it))
    assert long - short > 0.3 * 2 * VOICE_RATE


def test_a_long_sentence_has_no_gap_or_click_where_its_pieces_meet(
    model: Kokoro,
) -> None:
    maker = KokoroVoice(model, VOICES[HIS.voice], HERE)
    sounds = load_sounds({}).of(sentences().test[29]).sounds
    pieces = list(maker.make(sounds, 0))
    assert len(pieces) == 2
    speech = model.plan(sounds, maker.voice, maker.how(0))
    joined = np.concatenate(pieces)
    assert len(joined) == len(speech.text) * FRAME
    step = np.abs(np.diff(joined))
    near = step[len(pieces[0]) - RATE // 50 :][: RATE // 25]
    assert near.max() < step.max() / 2


def test_every_voice_is_as_loud_as_the_next(model: Kokoro) -> None:
    sounds = load_sounds(sentences().names)
    said = " ".join(list(sentences().hear.values())[:3])
    for name in VOICES:
        from robin.interface.voice import PLAIN, Choice

        one = load_voice(Choice(name, PLAIN), sounds, model=model)
        assert loudness(timed(one, said)[1]) == pytest.approx(-20, abs=1.5), name


def test_it_does_what_the_makers_own_program_does(model: Kokoro) -> None:
    """How long each sound is, and the pitch, from hexgrad's `kokoro` 0.9.4 in PyTorch
    on the same files. A mistake in ours would still be a voice, only a worse one."""
    gold = json.loads(Path(__file__).with_name("kokoro-gold.json").read_text())
    for one in gold:
        speech = model.plan(one["sounds"], voice(HERE / f"{one['voice']}.pt"))
        starts = [*speech.starts, len(speech.text)]
        assert np.diff(starts).tolist() == one["frames"]
        ours = speech.pitch[::10]
        assert np.abs(ours - np.array(one["pitch"])).max() < 0.5
