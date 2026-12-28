"""When he's awake. Only his name wakes him, and several things send him to sleep."""

import random

import pytest

from robin.body.attention import (
    FIRST,
    HELD,
    LIGHT,
    QUIET,
    STANDS,
    STAY,
    Attention,
    State,
)

ASLEEP, WAKING, AWAKE = State


class Clock:
    now = 100.0

    def __call__(self) -> float:
        return self.now


class Him:
    """Attention, ticked every 10 ms, with the light on and somebody speaking."""

    def __init__(self) -> None:
        self.clock = Clock()
        self.a = Attention(self.clock)
        self.lit = self.speech = True
        self.stay: float | None = None

    def go(self, seconds: float) -> State:
        for _ in range(round(seconds * 100)):
            self.clock.now += 0.01
            if self.stay is not None:
                self.a.stay(self.stay)
            if self.speech:
                self.a.speech()
            self.a.tick(self.lit)
        return self.a.state

    def wake(self) -> None:
        self.a.name(self.clock.now)
        assert self.go(0.01) is AWAKE


def test_nothing_that_the_mac_or_a_voice_can_do_wakes_him() -> None:
    him = Him()
    him.stay = 30
    assert him.go(100) is ASLEEP


def test_he_is_only_waking_until_his_light_is_seen() -> None:
    him = Him()
    him.lit = False
    him.a.name(him.clock.now)
    assert him.go(LIGHT - 0.05) is WAKING
    him.lit = True
    assert him.go(0.01) is AWAKE


def test_he_gives_up_waking_if_the_light_never_comes() -> None:
    him = Him()
    him.lit = False
    him.a.name(him.clock.now)
    assert him.go(LIGHT + 0.05) is ASLEEP
    assert him.a.why == "light"


def test_he_sleeps_if_the_light_is_lost_but_not_for_a_moment_without() -> None:
    him = Him()
    him.wake()
    him.lit = False
    assert him.go(LIGHT - 0.05) is AWAKE
    him.lit = True
    him.go(0.1)
    him.lit = False
    assert him.go(LIGHT - 0.05) is AWAKE
    assert him.go(0.1) is ASLEEP


def test_he_sleeps_if_the_mac_never_says_stay() -> None:
    him = Him()
    him.wake()
    assert him.go(FIRST - 0.1) is AWAKE
    assert him.go(0.2) is ASLEEP
    assert him.a.why == "mac quiet"


@pytest.mark.parametrize("seconds", [STAY, 1e9])
def test_one_stay_buys_thirty_seconds_at_most(seconds: float) -> None:
    him = Him()
    him.wake()
    him.a.stay(seconds)
    assert him.go(STAY - 0.1) is AWAKE
    assert him.go(0.2) is ASLEEP


def test_a_short_stay_never_shortens_what_he_has() -> None:
    him = Him()
    him.wake()
    him.a.stay(STAY)
    him.a.stay(-5)
    assert him.go(STAY - 0.1) is AWAKE


def test_he_sleeps_after_a_minute_without_speech_whatever_the_mac_says() -> None:
    him = Him()
    him.stay = 30
    him.wake()
    assert him.go(2 * QUIET) is AWAKE  # somebody is speaking
    him.speech = False
    assert him.go(QUIET - 0.1) is AWAKE
    assert him.go(0.2) is ASLEEP
    assert him.a.why == "nobody speaking"


def test_his_name_again_keeps_him_awake_and_moves_nothing_else() -> None:
    him = Him()
    him.wake()
    since = him.a.since
    him.go(FIRST - 1)
    him.a.name(him.clock.now)
    assert him.go(FIRST - 0.1) is AWAKE
    assert him.a.since == since
    assert him.go(0.2) is ASLEEP


def test_a_stay_from_last_time_buys_nothing_the_next_time() -> None:
    him = Him()
    him.wake()
    him.a.stay(STAY)
    him.a.sleep("the Mac said so")
    him.wake()
    assert him.go(FIRST + 0.1) is ASLEEP


def test_nothing_older_than_two_seconds_counts_as_after_his_name() -> None:
    him = Him()
    him.a.name(him.clock.now - 60)
    assert him.a.since == him.clock.now - HELD
    him.a.sleep("again")
    him.a.name(him.clock.now + 60)  # a clock that's ahead
    assert him.a.since == him.clock.now


def test_he_is_never_awake_without_his_name_whatever_happens() -> None:
    rnd = random.Random(1)
    for _ in range(300):
        him, named = Him(), False
        for _ in range(60):
            him.lit, him.speech = rnd.random() < 0.7, rnd.random() < 0.5
            him.stay = rnd.choice([None, -1, 5, 1e6])
            before = him.a.state
            if rnd.random() < 0.05:
                him.a.name(him.clock.now)
                named = True
            if rnd.random() < 0.05:
                him.a.sleep("?")
                named = False
            after = him.go(rnd.uniform(0, 3))
            if before is ASLEEP and not named:
                assert after is ASLEEP
            named = named and after is not ASLEEP


# ---- out, though nobody has talked to him ----


def test_only_what_he_sees_from_then_on_may_leave_while_hes_out() -> None:
    him = Him()
    assert not him.a.may_see(him.clock.now)
    him.a.wheels(may=True, asked=True, moving=False)
    now = him.clock.now
    assert him.a.looking and him.a.may_see(now) and not him.a.may_see(now - 0.01)
    assert him.a.state is ASLEEP and not him.a.may_hear(now)


def test_he_never_was_out_if_something_speaks_against_it() -> None:
    him = Him()
    him.a.wheels(may=False, asked=True, moving=True)
    assert not him.a.out and him.a.shut == 0


def test_whenever_he_stops_looking_his_eyes_have_to_close() -> None:
    """Even if he may look again within the same moment."""
    him = Him()
    him.a.wheels(may=True, asked=True, moving=False)
    him.a.wheels(may=False, asked=False, moving=False)
    him.a.wheels(may=True, asked=True, moving=False)
    assert him.a.out and him.a.shut == 1
    him.a.rest("the Mac said so")
    assert not him.a.looking and him.a.shut == 2


def test_awake_and_out_either_one_may_end_without_the_other() -> None:
    him = Him()
    him.a.name(him.clock.now)
    him.go(0.1)
    him.a.wheels(may=True, asked=True, moving=False)
    him.a.sleep("nobody speaking")
    assert him.a.looking and him.a.shut == 0
    him.a.name(him.clock.now)
    him.go(0.1)
    assert him.a.state is AWAKE
    him.a.wheels(may=False, asked=False, moving=False)
    assert him.a.looking and him.a.shut == 0


def test_hes_out_until_he_has_stood_still_for_a_while() -> None:
    him = Him()
    him.a.wheels(may=True, asked=True, moving=False)
    for moving in (True, False):
        him.clock.now += STANDS - 0.1
        him.a.wheels(may=True, asked=True, moving=moving)
        assert him.a.out
    him.clock.now += 0.2
    him.a.wheels(may=True, asked=False, moving=False)
    assert not him.a.out
