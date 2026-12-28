"""Parts that fail at the same moment, because they share a supply or a bus: he stops,
says which are silent, and can be driven again without being switched off and on."""

import pytest
from body_sim import World
from head_sim import Head
from safety_sim import Robot, cfg
from shared_faults import begin, end

from robin.body.wire import Eye, Eyes
from robin.head_link import FRESH
from robin.safety_link import Battery, Fault, Hazard, State

DROPS = Fault(0xFF)
DEPTHS = Fault.DEPTH_UP_SILENT | Fault.DEPTH_DOWN_SILENT
SILENT = Hazard.FLOOR_SILENT | Hazard.DEPTH_SILENT


def moving(speed: float, **knobs: float) -> Robot:
    return Robot(**knobs).cruise(speed)


# ---------------------------------------------------------------- a dip in his 5 V


@pytest.mark.parametrize("speed", [0, 250, -100])
@pytest.mark.parametrize("ms", [100, 300, 1000])
@pytest.mark.parametrize("sleepy", [0, 1])
def test_he_stops_for_a_dip_and_can_be_driven_again(
    speed: float, ms: int, sleepy: int
) -> None:
    """Afterwards the drop sensors have forgotten their settings. If they answer all the
    same, they see no floor, and that's a drop."""
    r = moving(speed, sleepy=sleepy)
    begin("5v-dips", r)
    r.run(ms)
    end("5v-dips", r)
    r.run(1500)
    assert r.state == State.STOPPED and r.speed == 0 and not r.contact
    to_blame = SILENT if sleepy else SILENT | Hazard(0xFF)
    assert r.causes & SILENT and not r.causes & ~to_blame
    assert r.status.faults == DROPS | DEPTHS
    r.run(20_000)
    assert r.state == State.STOPPED, "never by himself"
    assert r.status.battery is Battery.OK
    assert r.clear()
    r.start()
    r.drive(200)
    r.run(1000)
    assert r.state == State.RUN and r.speed > 190 and r.status.faults == Fault(0)


@pytest.mark.parametrize("sleepy", [0, 1])
@pytest.mark.parametrize("hold", [240, 350, 460])
@pytest.mark.parametrize("ms", [*range(10, 260, 10), 400])
def test_dips_are_never_blamed_on_the_relay(ms: int, hold: int, sleepy: int) -> None:
    """It lets go early, because what drives it has no power either. Three times running
    would lock him until he's switched off and on. The power may be back before it lets
    go, and the drop sensors answering, though they no longer measure anything."""
    r = Robot(relay_hold=hold, sleepy=sleepy)
    for _ in range(4):
        r.cruise(200)
        r.run(ms % 70)
        begin("5v-dips", r)
        r.run(ms)
        end("5v-dips", r)
        r.run(9000)
        assert not r.causes & ~(SILENT | Hazard(0xFF))
        if r.state == State.STOPPED:
            assert r.clear()


@pytest.mark.parametrize("silent", ["drop-sensors-gone", "depth-sensors-gone"])
def test_a_relay_that_lets_go_early_is_still_noticed(silent: str) -> None:
    """If only one kind of sensor is silent, their supply is still there."""
    r = moving(200, relay_hold=120)
    begin(silent, r)
    r.run(1500)
    assert Hazard.RELAY_TIMING in r.causes


@pytest.mark.parametrize("hold", [240, 350, 460])
@pytest.mark.parametrize("speed", [cfg("v_forward"), -cfg("v_reverse")])
def test_he_stays_on_the_floor_if_it_goes_just_before_an_edge(
    speed: float, hold: int
) -> None:
    """At every moment on the way. An edge that his depth sensors never saw, or he'd be
    slower. For the relay's whole range, as designed."""
    nearest = -1e9
    for when in range(0, 1200, 20):
        r = Robot(relay_hold=hold, cfg_depth_fitted=0, edge_on=1, edge_d=1e9)
        r.cruise(speed)
        front = cfg("front_x") if speed > 0 else -cfg("tail_x")
        r.set("edge_nx", 1 if speed > 0 else -1)
        r.set("edge_d", abs(r.x) + front + 0.6 * abs(speed))
        r.run(when)
        begin("5v-gone", r)
        r.run(2500)
        assert r.speed == 0
        nearest = max(nearest, r.overrun)
    assert -80 < nearest < 0, "it never came close, so this proved nothing"


def test_a_second_dip_while_the_sensors_are_starting() -> None:
    r = moving(200)
    for wait in (3500, 9000):
        begin("5v-dips", r)
        r.run(200)
        end("5v-dips", r)
        r.run(wait)
    r.run(25_000)  # the firmware cuts off the start-up that hangs after 20 s
    assert r.clear()
    r.start()


def test_the_lights_on_his_back_go_with_it() -> None:
    r = moving(0)
    assert "green" in r.lights()
    begin("5v-dips", r)
    r.run(20)
    assert r.lights() == ["off"] * 8
    end("5v-dips", r)
    r.run(20)
    assert r.lights() != ["off"] * 8


# ---------------------------------------------------------------- gone for good


@pytest.mark.parametrize(
    ("name", "faults", "why"),
    [
        ("5v-gone", DROPS | DEPTHS | Fault.BATTERY_SILENT, SILENT),
        ("drop-sensors-gone", DROPS | Fault.BATTERY_SILENT, Hazard.FLOOR_SILENT),
        ("depth-sensors-gone", DEPTHS, Hazard.DEPTH_SILENT),
    ],
)
def test_every_part_of_it_is_named_and_no_other(
    name: str, faults: Fault, why: Hazard
) -> None:
    r = moving(200)
    begin(name, r)
    r.run(6000)
    assert r.state == State.STOPPED and r.speed == 0
    assert r.causes == why and r.status.faults == faults
    assert not r.clear()
    end(name, r)
    r.run(9000)
    assert r.clear()
    r.start()


# ---------------------------------------------------------------- the head


def test_the_head_goes_dark_and_starts_afresh() -> None:
    h = Head()
    h.step(500)
    h.set("nod.pos", 2300)
    begin("5v-dips", head=h)
    h.step(300)
    assert not any(any(light) for light in h.lights) and not h.get("nod.torque")
    h.read(1 << 16)
    h.step(300)
    assert h.read(1 << 16) == b"", "it says nothing"
    end("5v-dips", head=h)
    h.step(500)
    assert h.read(1 << 16)


def test_both_can_lose_it_at_the_same_moment() -> None:
    r, h = moving(200), Head()
    h.step(500)
    begin("5v-dips", r, h)
    for _ in range(300):
        r.step(1)
        h.step(1)
    assert r.lights() == ["off"] * 8 and not any(any(x) for x in h.lights)
    assert r.state == State.STOPPED


def test_the_pi_falls_silent_when_a_dip_takes_his_lights() -> None:
    """With the Pi's real program between the two. It can only know what the lights
    showed in the last answer, and trusts that for a moment: decisions.md 48."""
    w = World(seed=3, pico=Robot())
    w.run(500)
    w.say_name()
    w.run(300)
    w.mac.say(Eyes(Eye.RIGHT))
    w.run(1500)
    assert w.visible and w.pico
    begin("5v-dips", w.pico, w.head)
    w.run(round(FRESH * 1000))
    w.wrong.clear()
    w.run(400)
    assert not w.visible
    end("5v-dips", w.pico, w.head)
    w.run(12_000)
    assert w.wrong == []
    assert not w.pico.hazards & SILENT
