"""The strip up his back. Judged by what the strip shows, which keeps its last colours
if the code behind it dies, as real NeoPixels do."""

import pytest
from safety_sim import Robot

from robin.safety_link import Battery, Protocol, Report, State, decode

BATTERY, CONTROLLER, SENSORS, MOTORS, PI, WIFI, MAC, CLAUDE = range(8)
WELL: dict[str, Report] = dict(wifi=Report.OK, mac=Report.OK, claude=Report.OK)


def running(**knobs: float) -> Robot:
    r = Robot(**knobs)
    r.pi.report(**WELL)
    return r.cruise(200)


def seen(r: Robot, ms: int = 2000) -> list[set[str]]:
    """Every colour each light shows over a while."""
    colours: list[set[str]] = [set() for _ in range(8)]
    for _ in range(ms // 50):
        r.run(50)
        for i, c in enumerate(r.lights()):
            colours[i].add(c)
    return colours


def test_all_green_when_all_is_well() -> None:
    assert seen(running()) == [{"green"}] * 8


def test_parked_is_not_trouble() -> None:
    r = Robot()
    r.pi.report(**WELL)
    r.run(1000)
    assert r.state == State.PARKED
    assert r.lights() == ["green"] * 3 + ["off"] + ["green"] * 4


def test_controller_light_swells_and_fades() -> None:
    r = running()
    levels: list[int] = []
    for _ in range(100):
        r.run(20)
        levels.append(r.light_level(CONTROLLER))
    assert min(levels) < 8 and max(levels) > 35


@pytest.mark.parametrize("pin", [1, 2, 3])
def test_controller_light_goes_steady_if_the_code_dies(pin: int) -> None:
    r = running(watchdog=0)
    r.set("hang_main", pin)
    r.run(100)
    levels: set[int] = set()
    for _ in range(100):
        r.run(20)
        levels.add(r.light_level(CONTROLLER))
    assert len(levels) == 1


@pytest.mark.parametrize(
    "knob,value,light",
    [
        ("bump_left", 1, SENSORS),
        ("button", 1, SENSORS),
        ("blind_floor", 0, SENSORS),
        ("dead_floor", 7, SENSORS),
        ("dead_depth", 0, SENSORS),
        ("motor_error", 1, MOTORS),
        ("cut_rs485_left", 1, MOTORS),
        ("stall_ms", 35, CONTROLLER),
    ],
)
def test_trouble_shows_on_its_own_light_and_no_other(
    knob: str, value: int, light: int
) -> None:
    r = running()
    r.set(knob, value)
    r.run(1000)
    assert r.state == State.STOPPED
    colours = seen(r)
    assert colours[light] == {"red"}
    for i, c in enumerate(colours):
        if i != light:
            assert "red" not in c and "amber" not in c, (i, c)


def test_a_stop_stays_red_until_it_is_acknowledged() -> None:
    r = running()
    r.set("bump_left", 1)
    r.run(1000)
    r.set("bump_left", 0)
    r.run(1000)
    assert r.lights()[SENSORS] == "red"
    assert r.clear()
    r.run(100)
    assert r.lights()[SENSORS] == "green"


def test_amber_while_getting_away() -> None:
    r = running()
    r.set("bump_left", 1)
    r.run(1000)
    assert r.clear()
    r.start()
    assert r.lights()[SENSORS] == "amber"


def test_charging_is_amber_not_red() -> None:
    r = Robot(charger=1)
    r.pi.report(**WELL)
    r.run(500)
    assert seen(r)[SENSORS] == {"amber"}


def test_pi_going_quiet() -> None:
    r = running()
    r.pi_alive = False
    r.run(1000)
    colours = seen(r)
    assert colours[PI] == {"red"}
    for i in (WIFI, MAC, CLAUDE):
        assert colours[i] == {"red", "off"}, "blinking red: no news"
    assert colours[SENSORS] == {"green"}
    r.pi_alive = True
    r.run(100)
    assert r.lights()[PI] == "amber", "back, but the stop hasn't been acknowledged"


@pytest.mark.parametrize(
    "name,light", [("wifi", WIFI), ("mac", MAC), ("claude", CLAUDE)]
)
@pytest.mark.parametrize(
    "report,colours",
    [
        (Report.OK, {"green"}),
        (Report.TROUBLE, {"amber"}),
        (Report.DOWN, {"red"}),
        (Report.UNKNOWN, {"red", "off"}),
    ],
)
def test_the_pis_reports(
    name: str, light: int, report: Report, colours: set[str]
) -> None:
    r = running()
    r.pi.report(**{name: report})
    r.run(50)
    now = seen(r)
    if name == "claude" and report == Report.UNKNOWN:
        colours = {"off"}  # nobody has asked him anything, which isn't a fault
    assert now[light] == colours
    assert all(now[i] == {"green"} for i in (WIFI, MAC, CLAUDE) if i != light)


@pytest.mark.parametrize("mac", [Report.TROUBLE, Report.DOWN, Report.UNKNOWN])
def test_no_news_of_claude_blinks_if_the_mac_is_not_fine(mac: Report) -> None:
    r = running()
    r.pi.report(mac=mac, claude=Report.UNKNOWN)
    r.run(50)
    assert seen(r)[CLAUDE] == {"red", "off"}


def test_no_news_of_claude_blinks_if_the_pi_goes_quiet() -> None:
    r = running()
    r.pi.report(claude=Report.UNKNOWN)
    r.run(1000)
    assert seen(r)[CLAUDE] == {"off"}
    r.pi_alive = False
    r.run(1000)
    assert seen(r)[CLAUDE] == {"red", "off"}


def test_an_old_report_goes_out_of_date() -> None:
    """The Pi is alive and sending, but whatever checked the Mac has died."""
    r = running()
    for _ in range(12):
        r.pi.report(wifi=Report.OK)
        r.run(1000)
    colours = seen(r)
    assert (
        colours[WIFI] == {"green"}
        and colours[MAC] == {"red", "off"}
        and colours[CLAUDE] == {"green"}
    )


# ---------------------------------------------------------------- battery


@pytest.mark.parametrize(
    "mv,colour,level",
    [
        (13200, "green", Battery.OK),
        (12400, "amber", Battery.LOW),
        (11800, "red", Battery.EMPTY),
    ],
)
def test_battery_levels(mv: int, colour: str, level: Battery) -> None:
    r = Robot(battery_mv=mv)
    r.run(1000)
    assert r.lights()[BATTERY] == colour
    assert r.status.battery == level and r.status.battery_mv == pytest.approx(mv, abs=2)
    assert r.status.battery_ma == 700


def test_a_brief_sag_is_not_a_flat_battery() -> None:
    r = running()
    r.set("battery_mv", 11500)
    r.run(1000)
    r.set("battery_mv", 13200)
    r.run(1000)
    assert r.lights()[BATTERY] == "green"


def test_a_charging_current_reaches_the_pi_as_negative() -> None:
    r = Robot(battery_ma=-3000)
    r.run(500)
    assert r.status.battery_ma == -3000


def test_battery_light_does_not_flicker_at_the_threshold() -> None:
    r = Robot(battery_mv=12450)
    r.run(1000)
    r.set("battery_mv", 12600)
    r.run(60000)
    assert r.lights()[BATTERY] == "amber"
    r.set("battery_mv", 12800)
    r.run(60000)
    assert r.lights()[BATTERY] == "green"


def test_a_dead_battery_sensor_blinks_but_does_not_stop_him() -> None:
    r = running()
    r.set("dead_battery", 1)
    r.run(4000)
    assert r.state == State.RUN and r.speed > 150
    assert seen(r)[BATTERY] == {"red", "off"}
    assert r.status.battery == Battery.UNKNOWN


def test_a_flat_battery_does_not_stop_him_either() -> None:
    """Deciding to stop for charge is the Pi's job."""
    r = running(battery_mv=11000)
    assert r.state == State.RUN


def health(p: Protocol) -> int:
    payload = decode(p.command()[:-1])
    assert payload
    return payload[10]


def test_reports_expire_on_the_pis_own_clock() -> None:
    now = [0.0]
    p = Protocol(clock=lambda: now[0])
    assert health(p) == 0
    p.report(wifi=Report.OK, claude=Report.DOWN)
    assert health(p) == 0b110001
    now[0] = 11
    assert health(p) == 0b110000
    now[0] = 1000
    assert health(p) == 0
