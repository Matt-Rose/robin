"""His hearing with its real models, on a voice that this Mac makes. Skipped wherever
there's neither. `pixi run interface-hear` is the proper test. This finds a break."""

import random
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.body.wire import RATE
from robin.interface.hearing import MODELS, Hearing, Samples
from robin.interface.trials.hear import listen, read, same
from robin.interface.trials.made_up import LOOPS, music

pytestmark = pytest.mark.skipif(
    not (MODELS.expanduser() / "encoder.int8.onnx").exists()
    or shutil.which("say") is None,
    reason="needs pixi run interface-fetch, and a Mac",
)


@pytest.fixture(scope="module")
def hearing() -> Hearing:
    from robin.interface.hearing_models import load as load_models

    people = load(STAND_IN).names
    return Hearing(load_models([p.name for p in people]), people)


def said(words: str, path: Path) -> Samples:
    how = ["say", "-v", "Daniel", "-o", str(path), f"--data-format=LEI16@{RATE}"]
    subprocess.run([*how, words], check=True)
    return read(path)


def test_he_hears_a_whole_sentence_and_nothing_in_a_noise(
    hearing: Hearing, tmp_path: Path
) -> None:
    words = "Can you tell me about [[slnc 700]] the garden, Marigold?"
    [(heard, _)] = listen(hearing, said(words, tmp_path / "x.wav"))
    assert same(heard.words, "Can you tell me about the garden Marigold")
    noise = np.random.default_rng(1).uniform(-0.2, 0.2, 5 * RATE).astype(np.float32)
    assert listen(hearing, noise) == []


@pytest.mark.skipif(not LOOPS.exists(), reason="needs the music that GarageBand brings")
def test_he_hears_what_is_said_over_music(hearing: Hearing, tmp_path: Path) -> None:
    """Music with stretches that Speech takes for a voice, but isn't sure about."""
    words = "What time is it in the kitchen?"
    voice = said(words, tmp_path / "x.wav")
    for tune in music(3, LOOPS, random.Random(777)):
        at = 10 * RATE
        mixed = tune[: 20 * RATE].copy()
        loud = np.sqrt(np.mean(mixed[at : at + len(voice)] ** 2))
        mixed *= np.sqrt(np.mean(voice**2)) / max(loud, 1e-4) * 10 ** (-15 / 20)
        mixed[at : at + len(voice)] += voice
        [(heard, _)] = listen(hearing, mixed)
        assert same(heard.words, words)
        assert heard.ended == pytest.approx((at + len(voice)) / RATE, abs=0.5)
