"""His hearing with its real models, on a voice that this Mac makes. Skipped wherever
there's neither. `pixi run agent-hear` is the proper test: this only finds a break."""

import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from robin.agent.hearing import MODELS, Hearing
from robin.agent.judge.hear import listen, read, same
from robin.agent.private import load
from robin.agent.prompts import STAND_IN
from robin.body.wire import RATE

pytestmark = pytest.mark.skipif(
    not (MODELS.expanduser() / "encoder.int8.onnx").exists()
    or shutil.which("say") is None,
    reason="needs pixi run agent-fetch, and a Mac",
)


def test_he_hears_a_whole_sentence_and_nothing_in_a_noise(tmp_path: Path) -> None:
    from robin.agent.hearing_models import load as load_models

    people = load(STAND_IN).people
    hearing = Hearing(load_models([p.name for p in people]), people)
    words = "Can you tell me about [[slnc 700]] the garden, Marigold?"
    path = tmp_path / "x.wav"
    how = ["say", "-v", "Daniel", "-o", str(path), f"--data-format=LEI16@{RATE}"]
    subprocess.run([*how, words], check=True)
    [(said, _)] = listen(hearing, read(path))
    assert same(said.words, "Can you tell me about the garden Marigold")
    noise = np.random.default_rng(1).uniform(-0.2, 0.2, 5 * RATE).astype(np.float32)
    assert listen(hearing, noise) == []
