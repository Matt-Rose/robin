"""What a copy of his record is sealed with."""

import pytest

from robin.agent import sealed
from robin.agent.sealed import MAGIC, NotWhole, WrongKey, seal, unseal
from robin.shared.config import Key

KEY = Key("an-invented-key-for-tests")
DATA = b"Bertram has a xylophone. " * 40


@pytest.fixture
def soon(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sealed, "SLOW", 1)


def test_its_slow_to_guess_and_opens_with_the_key() -> None:
    kept = seal(DATA, KEY)
    assert kept[len(MAGIC)] >= 17  # 2 to the power of that: 128 MB for each guess
    assert b"xylophone" not in kept and unseal(kept, KEY) == DATA


@pytest.mark.usefixtures("soon")
def test_no_other_key_opens_it() -> None:
    kept = seal(DATA, KEY)
    for other in ("an-invented-key-for-test", "An-invented-key-for-tests", "x"):
        with pytest.raises(WrongKey):
            unseal(kept, Key(other))


@pytest.mark.usefixtures("soon")
def test_no_two_are_alike() -> None:
    """Or somebody could tell which nights nothing was said."""
    one, two = seal(DATA, KEY), seal(DATA, KEY)
    start = len(MAGIC) + 1
    assert not any(one[i : i + 12] in two for i in range(start, len(one) - 12))


@pytest.mark.usefixtures("soon")
def test_a_single_bit_thats_wrong_is_noticed_wherever_it_is() -> None:
    kept = seal(b"a tuba", KEY)
    for at in range(len(kept)):
        for bit in (1, 128):
            bad = bytearray(kept)
            bad[at] ^= bit
            with pytest.raises((WrongKey, NotWhole)):
                unseal(bytes(bad), KEY)
    for length in range(len(kept)):
        with pytest.raises((WrongKey, NotWhole)):
            unseal(kept[:length], KEY)


@pytest.mark.usefixtures("soon")
def test_a_damaged_file_isnt_taken_for_a_wrong_key() -> None:
    kept = seal(DATA, KEY)
    for bad in (b"", kept[:-1], kept + b"x", b"SQLite format 3" + kept):
        with pytest.raises(NotWhole):
            unseal(bad, KEY)
