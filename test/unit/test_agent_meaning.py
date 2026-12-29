"""What a text means, by a model on this Mac: how its words are cut up for it, that only
the right file is ever loaded, and how it's fetched. How well it finds things is tried
with the real file: pixi run agent-look-up."""

import hashlib
import io
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from robin.agent import fetch_meaning as fetch, meaning

PIECES = "[UNK] [CLS] [SEP] nell ##s rat zoe ' ? tor ##toise 狗".split()
KNOWN = {w: i for i, w in enumerate(PIECES)}


@pytest.mark.parametrize(
    ("text", "its"),
    [
        ("Nell's rat?", "nell ' [UNK] rat ?"),
        ("nells", "nell ##s"),
        ("  Zoë \n TORTOISE", "zoe tor ##toise"),
        ("tortoiseshell", "[UNK]"),  # all of a word, or nothing
        ("狗狗", "狗 狗"),
        ("ra\u200bt", "rat"),
        ("nell" * 26, "[UNK]"),  # over 100 letters
        ("", ""),
    ],
)
def test_words_are_cut_up_as_the_model_learnt_them(text: str, its: str) -> None:
    ids = [KNOWN[p] for p in ["[CLS]", *its.split(), "[SEP]"]]
    assert meaning.pieces(text, KNOWN) == ids


def test_only_so_much_of_a_long_text_is_looked_at() -> None:
    ids = meaning.pieces("rat " * 999, KNOWN)
    assert len(ids) == meaning.LONGEST and ids[-1] == KNOWN["[SEP]"]


def test_each_text_has_its_own_row_whatever_goes_with_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A short one is filled up to the length of the longest, and that says nothing."""

    class Session:
        def __init__(self, *_: object, **how: object) -> None:
            assert how == {"providers": ["CPUExecutionProvider"]}

        def run(self, _: None, given: Mapping[str, Any]) -> list[Any]:
            ids = given["input_ids"]
            assert not given["token_type_ids"].any()
            out = np.zeros((*ids.shape, meaning.SIZE), np.float32)
            for at, i in np.ndenumerate(ids):
                out[*at, i] = 1
            return [out]

    monkeypatch.setattr(meaning.ort, "InferenceSession", Session)
    model = meaning.Model(b"", "\n".join(PIECES))
    texts = ["rat " * n + "nell" for n in range(1, 2 * meaning.AT_ONCE)]
    together = model.of(texts)
    assert np.allclose(np.linalg.norm(together, axis=1), 1)
    for text, row in zip(texts, together, strict=True):
        assert np.allclose(model.of([text])[0], row)
    assert model.of([]).shape == (0, meaning.SIZE)


def test_several_ways_to_say_it_have_one_row() -> None:
    row = meaning.middle(np.array([[1, 0], [0, 1]], np.float32))
    assert np.allclose(row, 0.5**0.5)


# ---- only the right file ----


@pytest.fixture
def right(monkeypatch: pytest.MonkeyPatch) -> dict[str, bytes]:
    files = {meaning.MODEL: b"a model", meaning.WORDS: "\n".join(PIECES).encode()}
    known = {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}
    monkeypatch.setattr(meaning, "SHA256", known)

    def what(model: bytes, words: str) -> object:
        return model, words

    monkeypatch.setattr(meaning, "Model", what)
    return files


def test_without_the_files_there_is_none_and_a_wrong_one_is_refused(
    tmp_path: Path, right: dict[str, bytes]
) -> None:
    assert meaning.load(tmp_path) is None
    for name, data in right.items():
        assert meaning.load(tmp_path) is None
        (tmp_path / name).write_bytes(data)
    model: Any = meaning.load(tmp_path)
    assert model == (right[meaning.MODEL], "\n".join(PIECES))
    for name, data in right.items():
        (tmp_path / name).write_bytes(data + b"x")
        with pytest.raises(meaning.WrongFile, match=name):
            meaning.load(tmp_path)
        (tmp_path / name).write_bytes(data)


# ---- fetching it ----


def web(files: Mapping[str, bytes], asked: list[str]) -> Callable[[str], Any]:
    def get(url: str) -> io.BytesIO:
        asked.append(url)
        [name] = [n for n, its in fetch.URLS.items() if its == url]
        return io.BytesIO(files[name])

    return get


def test_its_fetched_once_and_only_whats_wrong_is_fetched_again(
    tmp_path: Path, right: dict[str, bytes]
) -> None:
    folder, asked, said = tmp_path / "new" / "one", list[str](), list[str]()
    get = web(right, asked)
    fetch.fetch(folder, get, said.append, meaning.SHA256)
    assert {f.name: f.read_bytes() for f in folder.iterdir()} == right
    fetch.fetch(folder, get, said.append, meaning.SHA256)
    assert len(asked) == 2 and "here already" in said[-1]
    (folder / meaning.WORDS).write_bytes(b"something else")
    fetch.fetch(folder, get, said.append, meaning.SHA256)
    assert asked[2:] == [fetch.URLS[meaning.WORDS]]
    assert meaning.load(folder) is not None


def test_what_isnt_the_right_file_is_thrown_away(
    tmp_path: Path, right: dict[str, bytes]
) -> None:
    get = web({**right, meaning.MODEL: b"another"}, [])
    with pytest.raises(fetch.Refused, match=meaning.MODEL):
        fetch.fetch(tmp_path, get, lambda _: None, meaning.SHA256)
    assert [*tmp_path.iterdir()] == []


def test_it_comes_from_one_version_that_cant_change() -> None:
    assert fetch.URLS.keys() == meaning.SHA256.keys()
    for url in fetch.URLS.values():
        assert url.startswith("https://huggingface.co/sentence-transformers/")
        assert "/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/" in url
