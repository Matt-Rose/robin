"""His battery's steps: asking for a charge, not driving, and switching himself off."""

import re
import wave
from collections.abc import Callable
from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest
from body_sim import World
from safety_sim import Robot

from robin.body.battery import (
    ASK,
    BLIND,
    BLINDLY,
    HOLDS,
    OWED,
    REST,
    STOP,
    SURE,
    Battery,
)
from robin.body.battery_log import BatteryLog
from robin.body.goodbye import BEGIN, LIMP, MOST, PowerFile, recording
from robin.body.wire import (
    VOICE_RATE,
    Asleep,
    Charge,
    Counted,
    Kept,
    Speak,
    SpeakEnd,
    Speaking,
    Step,
    Voice,
)
from robin.safety_link import Battery as Level, Hazard, State, Status

IDLE, DRIVING, CHARGER = 0.7, 3.0, 3.0  # A: always, more when he drives, and going in
OHMS = 0.08
# Resting volts of four LiFePO4 cells by how full they are. Typical ones, not measured
CURVE = (
    *((0, 11.0), (0.03, 12.0), (0.07, 12.6), (0.1, 12.8), (0.2, 12.95)),
    *((0.4, 13.1), (0.7, 13.2), (0.95, 13.3), (1, 13.5)),
)


CONFIG = Path(__file__).parents[2] / "safety-controller/core/config.hpp"


@cache
def volts(name: str) -> float:
    """The safety controller's own limits, which its simulator doesn't give out."""
    [mv] = re.findall(rf"\bbattery_{name} = (\d+)", CONFIG.read_text())
    return int(mv) / 1000


@pytest.fixture(scope="module")
def example() -> Status:
    r = Robot()
    r.run(100)
    return r.status


class Pack:
    """A made-up battery, read as the safety controller does, and what he makes of it.
    The Mac's memory of it is real."""

    def __init__(self, example: Status, folder: Path, full: float) -> None:
        self._example = example
        self.log = BatteryLog(folder / "battery.json")
        self.ah = full * HOLDS
        self.now = 1000.0
        self.sign = 1  # of a current that flows out, as the sensor gives it
        self.known = True  # does the sensor answer?
        self.mac = True
        self.plugged = self.wants = False
        self.pull = DRIVING
        self.strong = False  # a charger that's soon at its highest voltage
        self.boot, self.booted = 1, self.now
        self._level, self._volts = Level.UNKNOWN, 0.0
        self.steps: list[Step] = []  # each that the Mac heard, once
        self.heard: list[Charge] = []
        self.start()

    def start(self) -> None:
        self.battery = Battery(self.time, self.sign)

    def time(self) -> float:
        return self.now

    def cycle(self) -> None:
        """Switched off and on."""
        self.boot += 1
        self.booted, self._level = self.now, Level.UNKNOWN
        self.start()

    @property
    def drives(self) -> bool:
        return self.wants and self.battery.may_drive

    def _measure(self, amps: float, passed: float) -> None:
        share = self.ah / HOLDS
        rest = next(
            v + (w - v) * (share - x) / (y - x)
            for (x, v), (y, w) in zip(CURVE, CURVE[1:], strict=False)
            if share <= y
        )
        if self.plugged and (share >= 0.999 or self.strong):
            rest = 14.15  # the charger holds 14.2 at its end of the lead
        now = rest - OHMS * amps
        first = self._level is Level.UNKNOWN
        self._volts += (now - self._volts) * (1 if first else min(1, passed / 5))
        low, empty = volts("low"), volts("empty")
        slack = 0 if first else volts("hysteresis")

        def level(v: float) -> Level:
            return Level.EMPTY if v < empty else Level.LOW if v < low else Level.OK

        was, sure = level(self._volts), level(self._volts - slack)
        if first or was > self._level:
            self._level = was
        elif sure < self._level:
            self._level = sure

    def run(self, seconds: float, each: float = 1) -> None:
        for _ in range(round(seconds / each)):
            self.now += each
            moving = self.drives
            amps = IDLE + self.pull * moving
            if self.plugged:
                amps = -0.2 if self.ah >= 0.999 * HOLDS else IDLE - CHARGER
            self.ah = min(max(self.ah - amps * each / 3600, 0), HOLDS)
            if self.known:
                self._measure(amps, each)
            speed = (200, 200) if moving else (0, 0)
            s = replace(
                self._example,
                uptime_ms=round(1000 * (self.now - self.booted)),
                boot=self.boot,
                state=State.RUN if moving else State.PARKED,
                hazards=Hazard.CHARGER if self.plugged else Hazard(0),
                applied=speed,
                measured=speed,
                battery=self._level if self.known else Level.UNKNOWN,
                battery_mv=round(1000 * self._volts),
                battery_ma=round(1000 * amps) * self.sign,
            )
            self.battery.tick(s)
            if self.mac and (m := self.battery.news()):
                self.heard.append(m)
                if not self.steps or self.steps[-1] is not m.step:
                    self.steps.append(m.step)
                if answer := self.log.hear("r", m):
                    self.battery.hear(answer)

    def until(self, step: Step, most: float = 12 * 3600) -> None:
        for _ in range(round(most / 10)):
            self.run(10)
            if self.battery.step is step:
                return
        raise AssertionError(f"never {step}: {self.steps}")

    def count(self) -> None:
        """From here on he knows how much is left."""
        self.run(2)
        left = Kept(self.boot, self.now - self.booted, self.ah, 0)
        self.log.hear("r", Charge(Step.FINE, None, False, False, left))
        self.start()
        self.run(2)


@pytest.fixture
def pack(example: Status, tmp_path: Path) -> Callable[[float], Pack]:
    return lambda full: Pack(example, tmp_path, full)


# ---- the steps ----


def test_a_battery_runs_down_in_steps_and_each_comes_once(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.4)
    p.count()
    p.until(Step.ASK)
    assert p.ah / HOLDS == pytest.approx(ASK, abs=0.01) and p.battery.may_drive
    p.until(Step.PARKED)
    assert p.ah / HOLDS == pytest.approx(STOP, abs=0.01) and not p.battery.may_drive
    p.until(Step.SLEEP)
    p.run(600)
    assert p.steps == [Step.FINE, Step.ASK, Step.PARKED, Step.SLEEP]


def test_without_a_count_the_voltage_is_enough(pack: Callable[[float], Pack]) -> None:
    p = pack(0.4)
    p.until(Step.PARKED)
    assert p.battery.step is Step.PARKED and p.heard[-1].left is None
    p.until(Step.SLEEP)
    assert p.steps == [Step.FINE, Step.PARKED, Step.SLEEP]


def test_the_voltage_springing_back_doesnt_let_him_drive(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.075)
    p.wants = True
    p.until(Step.PARKED)
    p.ah = 0.3 * HOLDS  # far more than any battery springs back
    p.run(3600)
    assert not p.battery.may_drive and p.battery.step is Step.PARKED


def test_a_long_pull_doesnt_end_his_driving(pack: Callable[[float], Pack]) -> None:
    """The battery only looks flat, while the motors pull. Then he may go on."""
    p = pack(0.11)
    p.pull = 5
    p.run(REST + 5)
    p.wants = True
    drove: list[bool] = []
    for _ in range(40):
        p.run(1)
        drove.append(p.drives)
    stopped = drove.index(False)
    assert stopped and any(drove[stopped:])
    assert Step.PARKED not in p.steps
    assert p.battery.step is Step.ASK  # but it's a sign


def test_he_stands_still_before_a_low_voltage_is_believed(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.085)
    p.run(REST + 5)
    p.wants = True
    while p.drives:
        p.run(0.1, 0.1)
        assert p.now < 2000
    stood = p.now
    while p.battery.step is Step.FINE:
        assert not p.drives
        p.run(0.1, 0.1)
    assert p.now - stood == pytest.approx(REST, abs=0.3)


def test_a_missing_reading_doesnt_stop_him(pack: Callable[[float], Pack]) -> None:
    p = pack(0.5)
    p.run(20)
    p.known = False
    p.run(3 * 3600)
    assert p.battery.may_drive and p.steps == [Step.FINE]
    p.known = True
    p.run(20)
    assert p.battery.may_drive


# ---- charging ----


@pytest.mark.parametrize("counted", [True, False])
@pytest.mark.parametrize("step", [Step.ASK, Step.PARKED, Step.SLEEP])
def test_a_charge_at_any_step_lets_him_drive_again(
    counted: bool, step: Step, pack: Callable[[float], Pack]
) -> None:
    if step is Step.ASK and not counted:
        pytest.skip("only the count can tell")
    p = pack(0.3)
    if counted:
        p.count()
    p.until(step)
    p.plugged = True
    p.run(10)
    assert p.battery.charging and not p.battery.may_drive and not p.battery.leaving
    p.run(3600 * OWED / (CHARGER - IDLE) + 120)
    p.plugged = False
    p.run(REST + 5)
    assert p.battery.may_drive


def test_a_short_charge_isnt_enough(pack: Callable[[float], Pack]) -> None:
    p = pack(0.09)
    p.until(Step.PARKED)
    for _ in range(3):  # and it adds up
        p.plugged = True
        p.run(3600 * OWED / (CHARGER - IDLE) * 0.3)
        p.plugged = False
        p.run(60)
        assert p.battery.step is Step.PARKED
    p.plugged = True
    p.run(3600 * OWED / (CHARGER - IDLE) * 0.3)
    p.plugged = False
    p.run(60)
    assert p.battery.may_drive


def test_what_he_uses_between_two_charges_doesnt_count(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.09)
    p.until(Step.PARKED)
    p.plugged = True
    p.run(3600 * OWED / (CHARGER - IDLE) * 0.9)
    p.plugged = False
    p.run(3600 * OWED / IDLE)
    p.plugged = True
    p.run(600)
    p.plugged = False
    p.run(REST + 5)
    assert not p.battery.may_drive


def test_with_a_silent_sensor_time_on_the_charger_counts(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.09)
    p.until(Step.PARKED)
    p.known, p.plugged = False, True
    p.run(BLINDLY / 2)
    assert p.battery.step is Step.PARKED
    p.run(BLINDLY / 2 + 60)
    p.plugged = False
    p.run(REST + 5)
    assert p.battery.may_drive


def test_switched_on_flat_with_the_charger_in_he_stays_up(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.02)
    p.plugged = True
    p.run(1200)
    assert p.steps == [Step.FINE]
    p.plugged = False
    p.ah = 0.02 * HOLDS
    p.until(Step.SLEEP, 60)


def test_full_is_noticed_and_then_he_knows_how_much_is_left(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.95)
    p.plugged = True
    p.run(3600)
    assert p.heard[-1].left == 1
    p.plugged = False
    p.run(3600)
    assert p.heard[-1].left == pytest.approx(1 - IDLE / HOLDS, abs=0.01)


def test_the_voltage_alone_doesnt_mean_that_hes_full(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.5)
    p.plugged = p.strong = True
    p.run(600)
    assert p.heard[-1].left is None


def test_the_sensor_may_be_the_other_way_round(pack: Callable[[float], Pack]) -> None:
    p = pack(0.5)
    p.sign = -1
    p.count()
    p.run(3600)
    assert p.heard[-1].left == pytest.approx(0.5 - IDLE / HOLDS, abs=0.01)


# ---- what the Mac remembers ----


def test_not_for_a_moment_does_he_forget_what_he_owes(
    pack: Callable[[float], Pack],
) -> None:
    """The answer may come between two readings."""
    p = pack(0.09)
    p.until(Step.PARKED)
    p.run(120)
    p.cycle()
    p.mac = False
    p.run(2)
    m = p.battery.news()
    assert m and m.asking
    answer = p.log.hear("r", m)
    assert answer
    p.battery.hear(answer)
    assert not p.battery.may_drive
    m = p.battery.news()
    assert m and m.step is Step.PARKED and m.kept.owed == pytest.approx(OWED, abs=0.01)


@pytest.mark.parametrize("hours, may", [(0.2, False), (0.8, True), (9, True)])
def test_a_charge_counts_though_the_mac_wasnt_there(
    hours: float, may: bool, pack: Callable[[float], Pack]
) -> None:
    p = pack(0.09)
    p.until(Step.PARKED)
    p.run(120)
    p.cycle()
    p.mac, p.plugged = False, True
    p.run(3600 * hours)
    p.plugged = False
    p.run(5)
    p.mac = True
    p.run(REST + 5)
    assert p.battery.may_drive is may


def test_full_counts_though_the_mac_wasnt_there(
    pack: Callable[[float], Pack],
) -> None:
    """Even if that took less than he owed."""
    p = pack(0.09)
    p.until(Step.PARKED)
    p.run(120)
    p.ah = HOLDS - 0.3
    p.cycle()
    p.mac, p.plugged = False, True
    p.run(3600)
    p.plugged = False
    p.run(5)
    p.mac = True
    p.run(REST + 5)
    assert p.battery.may_drive


def test_no_update_before_the_first_reading() -> None:
    now = 0.0
    waits = Battery(lambda: now)
    alone = Battery(lambda: now, expected=False)  # with no safety controller at all
    assert not waits.may_update and alone.may_update
    now = REST + 1  # it doesn't answer, and perhaps the update mends that
    assert waits.may_update


def test_he_wont_drive_until_the_mac_has_said_what_it_remembers(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.8)
    p.mac = False
    p.run(60)
    assert not p.battery.may_drive
    p.mac = True
    p.run(2)
    assert p.battery.may_drive


def test_the_count_outlasts_a_restart_of_his_program(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.5)
    p.count()
    p.run(100)
    p.start()
    p.now += 90
    p.run(120)
    assert p.heard[-1].left == pytest.approx(0.5, abs=0.02)


def test_switched_off_and_on_he_still_owes_a_charge(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.09)
    p.until(Step.PARKED)
    p.run(120)
    p.ah = 0.4 * HOLDS  # it sprang back. That alone doesn't count as a charge
    p.cycle()
    p.run(600)
    assert p.battery.step is Step.PARKED and not p.battery.may_drive
    assert not p.battery.may_update
    p.plugged = True  # nor does the higher voltage that a charger gives it
    p.run(120)
    p.plugged = False
    p.run(REST + SURE + 30)
    assert not p.battery.may_drive


def test_switched_off_the_count_is_forgotten_until_hes_full(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.5)
    p.count()
    p.run(120)
    assert p.heard[-1].left is not None
    p.cycle()
    p.mac = False  # until he has been on for longer than he had been then
    p.run(300)
    p.mac = True
    p.run(120)
    assert p.heard[-1].left is None


def test_charged_while_he_was_off_he_may_drive_again(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.09)
    p.until(Step.PARKED)
    p.run(120)
    p.ah = 0.95 * HOLDS
    p.cycle()
    p.run(REST + SURE + 30)
    assert p.battery.may_drive


def test_after_long_without_a_reading_the_count_is_unknown(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.5)
    p.count()
    p.known = False
    p.run(BLIND / 2)
    p.known = True
    p.run(120)
    assert p.heard[-1].left is not None
    p.known = False
    p.run(BLIND + 60)
    p.known = True
    p.run(120)
    assert p.heard[-1].left is None


def test_what_he_kept_is_never_more_than_a_minute_old(
    pack: Callable[[float], Pack],
) -> None:
    p = pack(0.5)
    p.count()
    p.heard.clear()
    p.run(600)
    times = [m.kept.uptime for m in p.heard]
    assert max(b - a for a, b in zip(times, times[1:], strict=False)) <= 61


def test_the_macs_memory_is_for_each_body(tmp_path: Path) -> None:
    kept = Kept(1, 2, 3, 0.5)
    log = BatteryLog(tmp_path / "x.json")
    assert log.hear("a", Charge(Step.FINE, 0.5, False, False, kept)) is None
    asking = Charge(Step.FINE, None, False, True, Kept(9, 9, None, 0))
    for memory in (log, BatteryLog(tmp_path / "x.json")):  # and after a restart
        assert memory.hear("a", asking) == Counted(kept)
        assert memory.hear("b", asking) == Counted(None)


# ---- in his real program, with the real safety controller ----


def flat(mv: float = 11_800, **knobs: float) -> World:
    return World(pico=Robot(battery_mv=mv, **knobs))


LINE = b"\1\2" * VOICE_RATE  # 1 s


def test_he_says_goodbye_and_switches_himself_off() -> None:
    w = flat()
    w.wake()
    w.run(10_000)
    assert w.got(Charge)[-1].step is Step.SLEEP and not w.power.asked
    w.mac.say(Speak(1, None, False))
    for _ in range(4):
        w.mac.say(Voice(LINE[:VOICE_RATE]))
    w.mac.say(SpeakEnd())
    w.run(2500)
    assert not w.power.asked
    said = w.ms
    while not w.power.asked:
        w.run(10)
        assert w.ms - said < 1000 * (BEGIN + LIMP)
    assert not any(w.head.get(f"{n}_torque") for n in ("nod", "roll", "turn"))
    assert w.speaker.heard == 2 * LINE
    assert w.got(Asleep)[-1].why == "battery"
    assert not w.wrong


@pytest.mark.parametrize("away", [False, True])
def test_something_else_that_he_was_saying_isnt_his_goodbye(away: bool) -> None:
    w = flat()
    w.lines[Step.SLEEP] = b"\5\6" * VOICE_RATE
    w.start()
    w.wake()
    while w.got(Charge)[-1].step is not Step.SLEEP:
        if w.ms % 900 == 0 and w.ms > 9000:
            w.mac.say(Speak(1, None, False))
            w.mac.say(Voice(LINE[:VOICE_RATE]))
            w.mac.say(Voice(LINE[:VOICE_RATE]))
            w.mac.say(SpeakEnd())
        w.run(100)
    w.net.away = w.net.stalled = away
    w.run(5000)
    if away:
        assert w.speaker.heard.endswith(w.lines[Step.SLEEP])
        return
    assert not w.power.asked  # though he has been quiet for 3 s
    w.mac.say(Speak(2, None, False))
    w.mac.say(Voice(b"\3\4" * (VOICE_RATE // 2)))
    w.mac.say(SpeakEnd())
    w.run(9000)
    assert w.power.asked and w.speaker.heard.endswith(b"\3\4" * 100)


def test_without_the_mac_he_says_it_himself() -> None:
    w = flat()
    w.lines[Step.SLEEP] = LINE
    w.net.away = True
    w.start()
    w.run(10_500)
    assert w.speaker.heard == LINE and not w.power.asked
    w.run(8000)
    assert w.speaker.heard == LINE and w.power.asked


def test_with_neither_he_goes_quietly() -> None:
    w = flat()
    w.net.away = True
    w.run(17_000)
    assert w.power.asked and not w.speaker.heard


def test_the_mac_may_choose_to_say_nothing() -> None:
    """At night, say. Then the recording isn't played either."""
    w = flat()
    w.lines[Step.SLEEP] = LINE
    w.start()
    w.run(10_000 + round(1000 * (BEGIN + LIMP)) + 1500)
    assert w.power.asked and not w.speaker.heard


def test_he_doesnt_talk_until_the_battery_is_gone() -> None:
    w = flat()
    w.run(10_500)
    w.mac.say(Speak(1, None, False))
    for _ in range(80):
        w.mac.say(Voice(LINE[:VOICE_RATE]))
    w.run(round(1000 * (MOST + LIMP)) + 1000)
    assert w.power.asked


def test_plugged_in_during_his_goodbye_he_stays() -> None:
    w = flat()
    w.run(11_000)
    assert w.got(Charge)[-1].step is Step.SLEEP
    assert w.pico
    w.pico.set("charger", 1)
    w.run(40_000)
    assert not w.power.asked
    w.say_name()
    w.run(1000)
    assert w.body.attention.state.name == "AWAKE"


def test_a_head_that_never_lets_go_doesnt_keep_him_on() -> None:
    """Nor does his name wake him meanwhile."""
    w = flat()
    w.head.set("nod_deaf", 1)  # so that his head never says that it's limp
    w.run(10_000 + round(1000 * BEGIN) + 1000)
    w.say_name()
    w.run(1500)
    assert w.body.attention.state.name == "ASLEEP" and not w.power.asked
    w.run(round(1000 * LIMP))
    assert w.power.asked


def test_not_in_the_middle_of_an_update() -> None:
    w = flat(13_200)
    w.mac.updates = replace(w.mac.updates, now=True)
    w.job.offer()
    w.run(4000)
    assert w.job.began
    assert w.pico
    w.pico.set("battery_mv", 11_000)
    w.run(40_000)
    assert w.got(Charge)[-1].step is Step.SLEEP and not w.power.asked
    w.job.finish()
    w.run(8000)
    assert w.power.asked and not w.wrong


def test_no_update_begins_once_hes_low() -> None:
    w = flat(12_300)
    w.run(15_000)
    assert w.got(Charge)[-1].step is Step.PARKED
    w.mac.updates = replace(w.mac.updates, now=True)
    w.job.offer()
    w.run(5000)
    assert not w.job.began
    assert w.pico
    w.pico.set("charger", 1)
    w.run(5000)
    assert w.job.began


def test_an_interrupted_update_isnt_finished_on_a_flat_battery() -> None:
    """That one doesn't wait for the Mac. Perhaps the battery is what interrupted it."""
    w = flat()
    w.job.offer("repair-a")
    w.run(12_000)
    assert not w.job.began
    w = flat(13_200)
    w.job.offer("repair-a")
    w.run(15_000)
    assert w.job.began


@pytest.mark.parametrize("away", [True, False])
def test_he_says_that_he_cant_drive_if_the_mac_cant(away: bool) -> None:
    w = flat(12_300)
    w.lines[Step.PARKED] = LINE
    w.net.away = away
    w.start()
    w.run(20_000)
    assert w.speaker.heard == LINE * away


def test_the_count_is_given_back_after_a_restart() -> None:
    w = flat(13_200)
    w.run(500)
    kept = w.mac.kept
    assert kept and w.pico
    w.mac.kept = replace(kept, left=3.0)
    w.start()
    w.run(2000)
    assert w.got(Charge)[-1].left == 0.4 and w.body.battery.may_drive


def test_charged_until_hes_full_he_may_drive_again() -> None:
    w = flat(12_300)
    w.run(12_000)
    assert w.got(Charge)[-1].step is Step.PARKED and not w.body.battery.may_drive
    assert w.pico
    w.pico.set("charger", 1)
    w.pico.set("battery_ma", -300)  # negative goes in
    w.pico.set("battery_mv", 14_150)
    w.run(80_000)
    w.pico.set("charger", 0)
    w.pico.set("battery_ma", 700)
    w.pico.set("battery_mv", 13_500)
    w.run(12_000)
    assert w.body.battery.may_drive
    assert w.got(Charge)[-1].left == pytest.approx(1, abs=0.01)


def test_another_connection_hears_it_again() -> None:
    w = flat(13_200)
    w.run(5000)
    w.mac.heard.clear()
    for pipe in w.pipes:
        pipe.cut()
    w.run(5000)
    assert w.got(Charge)


def test_on_the_mains_there_is_no_battery() -> None:
    w = World()
    w.wake()
    w.run(20_000)
    assert not w.got(Charge) and not w.body.battery.may_drive and not w.power.asked


def test_a_silent_controller_changes_nothing() -> None:
    w = flat(13_200)
    w.run(12_000)
    assert w.body.battery.may_drive
    w.pico_unplugged = True
    w.run(20_000)
    assert w.body.battery.step is Step.FINE and not w.power.asked


def test_his_recordings_never_reach_the_mac() -> None:
    w = World()
    w.run(500)
    assert w.body._mouth.say(LINE)  # pyright: ignore[reportPrivateUsage]
    w.run(2000)
    assert w.speaker.heard == LINE and not w.got(Speaking)


# ---- files ----


def test_a_recording_that_cant_be_played_is_none(tmp_path: Path) -> None:
    def make(name: str, rate: int, channels: int) -> Path:
        with wave.open(str(tmp_path / name), "wb") as f:
            f.setnchannels(channels)
            f.setsampwidth(2)
            f.setframerate(rate)
            f.writeframes(LINE)
        return tmp_path / name

    assert recording(make("a", VOICE_RATE, 1)) == LINE
    assert recording(make("b", 24_000, 1)) == b""
    assert recording(make("c", VOICE_RATE, 2)) == b""
    assert recording(tmp_path / "none") == b""
    (tmp_path / "d").write_bytes(b"not a sound")
    assert recording(tmp_path / "d") == b""


def test_he_asks_for_the_pi_to_be_switched_off_with_a_file(tmp_path: Path) -> None:
    PowerFile(tmp_path / "off").off()
    assert (tmp_path / "off").exists()
    PowerFile(tmp_path / "missing/off").off()  # and it's asked again
