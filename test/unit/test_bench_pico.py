"""The bench Pico's own rules, which hold whatever the Mac does."""

import pytest

from bench.pico import HEALTHY, BenchPico, Flag, Output, Pulse
from bench.simulated import PretendBench


class Bench:
    """Talks straight to the bench Pico, without the rig's own care."""

    def __init__(self) -> None:
        self.world = PretendBench()
        self.world.somebody = False
        self.pico = BenchPico(self.world.pico, self.world.clock)
        self.world.supply.volts_set = 13.0
        self.talk(0.6)

    def talk(self, seconds: float) -> None:
        for _ in range(round(seconds / 0.05)):
            self.pico.send()
            self.world.sleep(0.05)
            self.pico.poll()

    def press(self, seconds: float = 0.2) -> None:
        self.world.press_for(seconds)
        self.talk(seconds + 0.1)

    def choose(self, name: str, batch: int = 1) -> None:
        self.pico.power, self.pico.batch = False, batch
        self.pico.profile = self.pico.profiles[name].index
        self.talk(0.1)

    def ask(self) -> bool:
        self.pico.power = True
        self.talk(0.1)
        return self.on

    @property
    def on(self) -> bool:
        return self.world.get("power") == 1

    def flag(self, flag: Flag) -> bool:
        assert self.pico.state is not None
        return flag in self.pico.state.flags


@pytest.fixture
def bench() -> Bench:
    return Bench()


def test_it_says_what_its_profiles_allow(bench: Bench) -> None:
    allowed = {
        name: (p.max_volts, p.max_amps, p.trip_volts, p.needs_press)
        for name, p in bench.pico.profiles.items()
    }
    assert allowed == {
        "safety_board": (14.6, 1.0, 15.0, False),
        "robot": (14.6, 3.2, 15.0, True),
        "motor": (19.5, 3.2, 20.0, True),
        "head": (13.5, 4.0, 14.0, True),
    }


def test_nothing_is_on_until_it_is_asked_for(bench: Bench) -> None:
    assert not bench.on
    bench.choose("safety_board")
    assert not bench.on
    assert bench.ask()


def test_a_quiet_mac_loses_the_power_and_every_output_within_a_second(
    bench: Bench,
) -> None:
    bench.pico.outputs = HEALTHY
    bench.choose("safety_board")
    assert bench.ask() and bench.world.get("outputs") == HEALTHY
    bench.world.sleep(0.9)
    assert bench.on
    bench.world.sleep(0.15)
    assert not bench.on
    assert bench.world.get("outputs") == 0


def test_the_power_does_not_come_back_with_the_mac(bench: Bench) -> None:
    bench.choose("safety_board")
    assert bench.ask()
    bench.world.sleep(1.5)
    bench.talk(0.5)  # still asking for it
    assert not bench.on
    bench.pico.power = False
    bench.talk(0.1)
    assert bench.ask()


def test_an_unknown_profile_gets_nothing(bench: Bench) -> None:
    bench.pico.profile, bench.pico.batch = 9, 1
    bench.talk(0.1)
    bench.press()
    assert not bench.ask()


def test_moving_needs_a_press(bench: Bench) -> None:
    bench.choose("robot")
    assert not bench.ask()
    bench.choose("robot")
    bench.press()
    assert bench.ask()


def test_a_press_does_not_switch_on_what_was_refused(bench: Bench) -> None:
    bench.choose("robot")
    assert not bench.ask()
    bench.press()
    assert not bench.on


def test_each_batch_needs_a_new_press(bench: Bench) -> None:
    bench.choose("robot", batch=1)
    bench.press()
    assert bench.ask()
    bench.choose("robot", batch=2)
    assert not bench.ask()


def test_a_button_held_down_from_before_is_not_a_press(bench: Bench) -> None:
    bench.world.press_for(3)
    bench.talk(0.2)
    bench.choose("robot", batch=1)
    bench.talk(0.5)
    assert bench.flag(Flag.BUTTON) and not bench.flag(Flag.PERMITTED)


def test_a_crackle_on_the_button_is_not_a_press(bench: Bench) -> None:
    bench.choose("robot")
    bench.press(0.02)
    assert not bench.flag(Flag.PERMITTED)


def test_a_press_runs_out_after_two_minutes(bench: Bench) -> None:
    bench.choose("robot")
    bench.press()
    assert bench.ask()
    bench.talk(119)
    assert bench.on
    bench.talk(1.5)
    assert not bench.on


def test_changing_the_profile_needs_the_power_off_first(bench: Bench) -> None:
    bench.choose("robot")
    bench.press()
    assert bench.ask()
    bench.pico.profile = bench.pico.profiles["head"].index  # the press would allow it
    bench.talk(0.1)
    assert not bench.on


def test_it_cuts_the_power_itself_if_the_voltage_is_too_high(bench: Bench) -> None:
    """Whatever the supply was told, and whatever its own trip is set to."""
    bench.choose("safety_board")
    bench.world.supply.volts_set = 14.6
    bench.talk(0.5)
    assert bench.ask()
    bench.talk(1)
    assert bench.on
    bench.world.supply.volts_set = 15.6
    bench.talk(0.6)
    assert not bench.on and bench.flag(Flag.OVER)
    bench.world.supply.volts_set = 13.0
    bench.talk(1)
    assert not bench.on  # until it's asked for again


def test_an_output_is_what_the_mac_asked_for(bench: Bench) -> None:
    bench.pico.outputs = Output.STOP_RELEASED | Output.RUNNING
    bench.talk(0.1)
    assert bench.world.get("outputs") == Output.STOP_RELEASED | Output.RUNNING


RESET = HEALTHY & ~Output.RUNNING


def pulses(bench: Bench) -> bool:
    return bench.world.get("pulses") == 1


def on_in_reset(bench: Bench, profile: str = "safety_board") -> None:
    bench.pico.outputs = RESET
    bench.choose(profile)
    bench.press()
    assert bench.ask() and not pulses(bench)


@pytest.mark.parametrize("pulse", [Pulse.PULSING, Pulse.LOW, Pulse.HIGH])
def test_it_makes_the_relays_pulse_with_him_in_reset(
    bench: Bench, pulse: Pulse
) -> None:
    on_in_reset(bench)
    bench.pico.pulse = pulse
    bench.talk(0.1)
    assert pulses(bench) and bench.flag(Flag.PULSES)
    bench.pico.pulse = Pulse.LISTEN
    bench.talk(0.1)
    assert not pulses(bench) and not bench.flag(Flag.PULSES)


def test_the_two_picos_never_drive_the_pulse_at_once(bench: Bench) -> None:
    """Even if the Mac lets him run without stopping the pulse first."""
    on_in_reset(bench)
    bench.pico.pulse = Pulse.HIGH
    bench.talk(0.1)
    for outputs in (HEALTHY, RESET, HEALTHY):
        bench.pico.outputs = outputs
        bench.pico.send()
        for _ in range(20):
            before = pulses(bench)
            bench.world.sleep(0.001)
            in_reset = not int(bench.world.get("outputs")) & Output.RUNNING
            assert in_reset or not (pulses(bench) or before)
        assert pulses(bench) == (outputs == RESET)
        assert (bench.world.get("outputs") == HEALTHY) == (outputs == HEALTHY)
    assert bench.world.get("fights") == 0


@pytest.mark.parametrize("profile", ["robot", "head"])
def test_it_never_makes_the_pulse_with_motors_there(bench: Bench, profile: str) -> None:
    on_in_reset(bench, profile)
    bench.pico.pulse = Pulse.PULSING
    bench.talk(0.2)
    assert not pulses(bench)


def test_it_stops_making_the_pulse_when_the_power_goes(bench: Bench) -> None:
    on_in_reset(bench)
    bench.pico.pulse = Pulse.PULSING
    bench.talk(0.1)
    assert pulses(bench)
    bench.pico.power = False
    bench.talk(0.1)
    assert not pulses(bench)


def test_damaged_messages_do_not_count_as_talking(bench: Bench) -> None:
    bench.choose("safety_board")
    assert bench.ask()
    sent: list[bytes] = []
    copy = BenchPico(Sink(sent), bench.world.clock)
    copy.power, copy.batch, copy.profile = True, 1, bench.pico.profile
    for _ in range(30):
        copy.send()
    for packet in sent:
        spoiled = bytearray(packet)
        spoiled[-2] ^= 0x55  # in its checksum
        bench.world.pico.write(bytes(spoiled))
        bench.world.sleep(0.05)
    assert not bench.on


class Sink:
    def __init__(self, to: list[bytes]) -> None:
        self._to = to

    def read(self, size: int, /) -> bytes:
        return b""

    def write(self, data: bytes, /) -> None:
        self._to.append(data)
