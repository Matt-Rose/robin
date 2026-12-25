"""The wake word's judge: what counts, and that it gives nothing away."""

import importlib.util
import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from robin.body.wire import PIECE, RATE

ROOT = Path(__file__).resolve().parents[2]


if not (ROOT / "body").exists():
    # The other components' sabotage runs copy only their own folders.
    pytest.skip("a copy without this component", allow_module_level=True)


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("judge", ROOT / "body" / "judge.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


judge = _load()


class Loudest:
    """As sure as the sound is loud."""

    def feed(self, data: bytes, /) -> float:
        return float(np.abs(np.frombuffer(data, "<i2")).max()) / 10000

    def reset(self) -> None:
        pass


def record(path: Path, *parts: tuple[float, float], rate: int = RATE) -> Path:
    """Seconds, and how loud: what Loudest makes of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    channels = 2 if rate != RATE else 1
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        for seconds, loud in parts:
            one = np.full(round(seconds * rate), loud * 10000, "<i2")
            both = np.zeros((len(one), channels), "<i2")
            both[:, 0] = one
            w.writeframes(both.tobytes())
    return path


@pytest.mark.parametrize("rate", [16000, 48000])
def test_each_waking_counts_once(rate: int, tmp_path: Path) -> None:
    parts = [(2.0, 0.0), (0.4, 0.72), (2.0, 0.0), (0.2, 0.52), (3.0, 0.0)]
    found = judge.listen(record(tmp_path / "a.wav", *parts, rate=rate), Loudest())
    assert found.best == pytest.approx(0.72, abs=0.08)
    assert found.hits[0.5] == 2 and found.hits[0.6] == 1 and found.hits[0.9] == 0
    assert found.seconds == pytest.approx(7.6 + 1, abs=2 * PIECE)


def some(n: int, best: float) -> list[Any]:
    return [judge.Listened(1, best) for _ in range(n)]


def days(n: float, wrong: dict[float, int]) -> list[Any]:
    hits = {level: wrong.get(level, 0) for level in judge.LEVELS}
    return [judge.Listened(n * 86400, 0.9, hits)]


def test_adults_and_children_are_judged_apart() -> None:
    quiet = days(3, {})
    assert judge.judge(some(20, 0.9), some(20, 0.9), quiet)[1]
    # 18 of 20 is enough, and 17 isn't, however well the others do.
    mostly = some(18, 0.9) + some(2, 0.1)
    fewer = some(17, 0.9) + some(3, 0.1)
    assert judge.judge(some(200, 0.9), mostly, quiet)[1]
    assert not judge.judge(some(200, 0.9), fewer, quiet)[1]
    assert not judge.judge(fewer, some(200, 0.9), quiet)[1]


def test_he_may_wake_wrongly_once_a_day_and_the_level_is_found() -> None:
    heard = some(20, 0.85)
    lines, good = judge.judge(heard, heard, days(3, {0.5: 9, 0.6: 4, 0.7: 3}))
    assert good and "0.70 sure" in lines[-1]
    assert not judge.judge(heard, heard, days(3, dict.fromkeys(judge.LEVELS, 4)))[1]


def test_too_little_proves_nothing() -> None:
    heard, quiet = some(20, 1), days(3, {})
    for few in (
        (heard[1:], heard, quiet),
        (heard, [], quiet),
        (heard, heard, days(2.9, {})),
        (heard, heard, []),
    ):
        lines, good = judge.judge(*few)
        assert not good and "Too little" in lines[-1]


def _pretend(model: Path, path: Path) -> Any:
    return judge.listen(path, Loudest())


def test_it_prints_totals_and_never_a_name(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "private"
    record(folder / "adults" / "somebody.wav", (1, 0.9))
    record(folder / "children" / "somebody-else.wav", (1, 0.2))
    record(folder / "ordinary" / "tuesday.wav", (2, 0.0))
    model = tmp_path / "model.onnx"
    model.write_bytes(b"")
    monkeypatch.setattr(judge, "ProcessPoolExecutor", Here)
    argv = [str(folder), "--model", str(model)]
    assert judge.main(argv, one=_pretend) == 1
    out = capsys.readouterr().out
    assert "1 adults' and 1 children's" in out and "100%" in out
    assert not any(x in out for x in ("somebody", "tuesday", "private"))
    (folder / "adults" / "somebody.wav").write_bytes(b"not sound")
    with pytest.raises(SystemExit):
        judge.main(argv, one=_pretend)
    assert "somebody" not in capsys.readouterr().err


class Here:
    """Instead of the pool, whose processes can't load this file."""

    def __init__(self, processes: int) -> None:
        pass

    def __enter__(self) -> Here:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    map = staticmethod(map)


def test_recordings_never_go_in_this_repository(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        judge.main([str(ROOT / "body"), "--model", str(ROOT / "README.md")])
