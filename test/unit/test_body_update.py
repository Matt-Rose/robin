"""When he may be updated, and what the Mac remembers about it. The simulated installing
program begins as the real one does, and complains if the light isn't showing then."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from body_sim import World
from listener_sim import sweeping

from robin.body.update import (
    AGAIN,
    ASLEEP,
    REPAIR,
    SILENT,
    Answer,
    Files,
    Found,
    Updating,
)
from robin.body.versions import BACK, LOOKED, WAITED, Versions
from robin.body.wire import Held, Package, Stage, Update, Updates
from robin.head_link import Sign

NOW = Updates((), True, "")


def world(now: bool = True) -> World:
    w = World(seed=1)
    if now:
        w.mac.updates = NOW
    w.run(500)
    return w


def stages(w: World) -> list[Stage]:
    return [u.stage for u in w.got(Update)]


# ---- when one may begin ----


def test_it_begins_once_the_mac_has_noted_it_and_the_light_shows() -> None:
    w = world()
    w.job.offer()
    w.run(2000)
    assert w.job.began and sweeping(w.head.lights) and not w.wrong
    assert stages(w) == [Stage.WAITING, Stage.STARTING, Stage.APPLYING]


def test_nothing_begins_while_the_light_is_still_to_come() -> None:
    w = world()
    w.head.set("cut_to_board", 1)
    w.job.offer()
    w.run(800)
    assert not w.job.began
    w.head.set("cut_to_board", 0)
    w.run(1500)
    assert w.job.began and not w.wrong


def test_without_the_light_it_gives_up_says_so_and_tries_again_later() -> None:
    w = world()
    w.unplugged = True
    w.job.offer()
    w.run(7000)
    assert not w.job.began and all(not a.go for a in w.job.answers)
    assert (w.got(Update)[-1].stage, w.got(Update)[-1].why) == (Stage.READY, "no light")
    w.unplugged = False
    w.run(3000)
    assert not w.job.began and not sweeping(w.head.lights)


def updating(job: Files | None = None) -> tuple[Updating, list[float], World]:
    """Only the rules, on a clock that can jump."""
    w, now = World(seed=1), [1000.0]
    w.job.offer()
    return Updating(job or w.job, lambda: now[0]), now, w


def tick(u: Updating, asleep: bool = True, connected: bool = True) -> None:
    u.tick(asleep, connected, u.light, u.light)


def test_it_waits_until_he_has_been_asleep_for_ten_minutes() -> None:
    u, now, w = updating()
    u.hear(Updates((), False, "a"))
    tick(u, asleep=False)
    for _ in range(int(ASLEEP) - 1):
        now[0] += 1
        tick(u)
    assert not u.light and not w.job.answers[-1].go
    now[0] += 1.1
    tick(u)
    tick(u)
    assert u.light and w.job.answers[-1].go == "a"


def test_waking_starts_the_ten_minutes_again() -> None:
    u, now, _ = updating()
    u.hear(Updates((), False, "a"))
    now[0] += ASLEEP - 10
    tick(u, asleep=False)
    now[0] += 20
    tick(u)
    assert not u.light


@pytest.mark.parametrize(
    ("id", "name"), [("a", "libc6"), ("b", "robin"), ("repair-a", "libc6")]
)
def test_it_isnt_told_to_begin_at_the_moment_he_wakes(id: str, name: str) -> None:
    """The head still shows the light then, for as long as nothing else was asked.
    A new program and a repair don't wait for the Mac, but they do wait for this."""
    u, now, w = updating()
    w.job.found = Found(Stage.READY, id, (Package(name, "1", "2"),))
    u.hear(Updates((), True, id))
    u.tick(True, True, False, False)
    assert u.light and not w.job.answers[-1].go
    now[0] += 0.01
    u.tick(False, True, True, True)
    assert not w.job.answers[-1].go and not u.busy


def test_the_light_that_didnt_come_is_tried_again_after_ten_minutes() -> None:
    u, now, _ = updating()
    u.hear(Updates((), True, "a"))
    for _ in range(70):
        u.tick(True, True, False, False)
        now[0] += 0.1
    assert not u.light
    now[0] += AGAIN
    u.tick(True, True, False, False)
    assert u.light


def test_it_doesnt_begin_until_the_mac_has_written_it_down() -> None:
    u, now, w = updating()
    u.hear(NOW)
    for _ in range(20):
        now[0] += 1
        tick(u)
    assert not u.light and not any(a.go for a in w.job.answers)
    assert (news := u.news()) and news.stage is Stage.STARTING
    u.hear(Updates((), True, "another"))
    tick(u)
    assert not u.light


def test_what_the_mac_said_before_the_connection_broke_doesnt_count() -> None:
    u, now, w = updating()
    u.hear(Updates((Held("x", "1"),), True, "a"))
    tick(u, connected=False)
    now[0] += 1
    tick(u)
    assert not u.light and w.job.answers[-1].held is None


def test_the_versions_that_are_held_are_passed_on() -> None:
    w = world(now=False)
    w.run(600)
    assert w.job.answers[-1].held == ()
    w.mac.say(Updates((Held("x", "1"),), False, ""))
    w.run(700)
    assert w.job.answers[-1].held == (Held("x", "1"),)
    w.mac.away = True
    w.run(8000)
    assert w.job.answers[-1].held is None


def test_nothing_begins_while_hes_awake_and_his_name_comes_first() -> None:
    w = world()
    w.wake()
    w.job.offer()
    w.run(3000)
    assert not w.job.began
    w.job.found = Found()
    w.run(600)  # until he has heard that it's gone
    w.body.attention.sleep("test")
    w.run(500)
    w.say_name()
    w.run(350)
    w.job.offer()
    w.run(1000)
    assert not w.job.began and w.body.attention.state.value == 2


def test_his_name_doesnt_stop_one_that_has_begun() -> None:
    w = world()
    w.job.offer()
    w.run(2000)
    assert w.job.began
    w.say_name()
    w.run(3000)
    assert w.body.attention.state.value == 0 and sweeping(w.head.lights)
    assert Sign.EARS not in w.visible and not w.wrong


def test_his_name_just_as_it_begins_comes_too_late() -> None:
    """For a moment it has begun, and his own program hasn't heard yet."""
    for ms in range(0, 700, 20):
        w = world()
        w.job.offer()
        while not w.job.answers[-1].go:
            w.run(10)
        w.run(ms)
        w.say_name(0.01)
        for _ in range(40):
            w.run(50)
            assert not w.job.began or sweeping(w.head.lights), ms
        assert w.job.began and w.body.attention.state.value == 0 and not w.wrong


def test_an_installing_program_that_never_begins_doesnt_keep_him_deaf() -> None:
    w = world()
    w.job.offer()
    w.job.step = lambda: None  # it hangs
    w.run(20_000)
    assert not sweeping(w.head.lights)
    assert w.got(Update)[-1].why == "it doesn't begin"
    w.say_name()
    w.run(1000)
    assert w.body.attention.state.value == 2


@pytest.mark.parametrize("what", ["his own program", "a repair", "both"])
def test_only_the_systems_own_packages_need_the_mac(what: str) -> None:
    w = World(seed=1)
    w.net.away = True
    if what == "a repair":
        w.job.offer(REPAIR + "a")
    elif what == "his own program":
        w.job.offer("a", "robin")
    else:
        w.job.offer("a", "robin", "libc6")
    w.run(3000)
    assert bool(w.job.began) == (what != "both") and not w.wrong


# ---- after the restart ----


def restarted(w: World) -> None:
    """The head has power all along, and carries on with its light alone."""
    w.stuck = True
    w.run(5000)
    w.stuck = False
    w.start()


def test_the_light_doesnt_blink_as_he_starts_again() -> None:
    w = world()
    w.job.offer()
    w.run(2000)
    restarted(w)
    w.job.is_locked = False
    for _ in range(100):
        w.run(10)
        assert sweeping(w.head.lights), w.ms


def test_the_light_stays_until_the_card_is_seen_to_be_locked() -> None:
    w = world()
    w.job.offer()
    w.run(2000)
    restarted(w)
    w.job.finish()
    w.job.is_locked = False
    w.run(3000)
    assert sweeping(w.head.lights)
    w.job.is_locked = True
    w.run(1500)
    assert not sweeping(w.head.lights)
    assert w.got(Update)[-1].last == "a"


def test_it_stays_through_a_repair_too() -> None:
    w = world()
    w.job.offer()
    w.run(2000)
    restarted(w)
    w.job.is_locked = True
    w.job.offer(REPAIR + "a")
    for _ in range(100):
        w.run(100)
        assert sweeping(w.head.lights)
    assert len(w.job.began) == 2 and not w.wrong


def test_an_installing_program_that_says_nothing_doesnt_keep_it_on() -> None:
    w = world()
    w.job.offer()
    w.run(2000)
    restarted(w)
    w.job.found, w.job.is_locked = None, True
    w.run(int(SILENT * 1000) - 5000)
    assert sweeping(w.head.lights)
    w.run(7000)
    assert not sweeping(w.head.lights)


# ---- the two files ----


def test_the_two_programs_understand_each_other(tmp_path: Path) -> None:
    found, answer = tmp_path / "state.json", tmp_path / "update.json"
    f = Files(found, answer, tmp_path)
    assert f.read() is None and not f.locked()
    f.write(Answer((Held("a", "1"),), "x", 2.5))
    assert json.loads(answer.read_text()) == {
        "held": [{"name": "a", "version": "1"}],
        "go": "x",
        "at": 2.5,
    }
    found.write_text(
        '{"stage": "ready", "id": "x", "packages": [["a", "", "1"]], "last": "w"}'
    )
    assert f.read() == Found(Stage.READY, "x", (Package("a", "", "1"),), last="w")
    for nonsense in ("", "[]", '{"stage": "ready"}', '{"stage": "x", "packages": []}'):
        found.write_text(nonsense)
        assert f.read() is None


@pytest.mark.parametrize(
    "root, card, ro, locked",
    [
        ("overlayroot / overlay rw", "ro,relatime", "1", True),
        ("overlayroot / overlay rw", "ro,relatime", "0", False),
        ("overlayroot / overlay rw", "rw,relatime", "1", False),
        ("/dev/vda2 / ext4 ro", "ro,relatime", "1", False),
    ],
)
def test_the_card_is_locked_only_if_all_of_it_is(
    root: str, card: str, ro: str, locked: bool, tmp_path: Path
) -> None:
    (tmp_path / "proc").mkdir()
    (tmp_path / "sys/class/block/vda2").mkdir(parents=True)
    mounts = f"/dev/vda2 /media/root-ro ext4 {card} 0 0\n{root} 0 0\n"
    (tmp_path / "proc/mounts").write_text(mounts)
    (tmp_path / "sys/class/block/vda2/ro").write_text(ro + "\n")
    assert Files(tmp_path, tmp_path, tmp_path).locked() == locked


# ---- what the Mac remembers ----

LIBC = (Package("libc6", "1", "2"),)


def said(stage: Stage, id: str = "", last: str = "", card: str = "one") -> Update:
    return Update(stage, id, LIBC if id else (), "", last, card, 0)


@pytest.fixture
def now() -> list[float]:
    return [1e9]


@pytest.fixture
def mac(tmp_path: Path, now: list[float]) -> Versions:
    return Versions(tmp_path / "versions.json", lambda: now[0])


def begin(mac: Versions) -> None:
    assert mac.hear("r", said(Stage.READY, "a")) == Updates((), False, "")
    assert mac.hear("r", said(Stage.STARTING, "a")) == Updates((), False, "a")
    mac.hear("r", said(Stage.APPLYING, "a"))


def test_one_that_he_comes_back_from_isnt_held(mac: Versions, now: list[float]) -> None:
    begin(mac)
    mac.hear("r", said(Stage.WAITING, last="a"))
    now[0] += BACK
    assert mac.look() == [] and mac.held == []


def test_one_that_went_in_isnt_blamed_for_what_goes_wrong_later(mac: Versions) -> None:
    begin(mac)
    other = (Package("bash", "1", "2"),)
    mac.hear("r", Update(Stage.TROUBLE, "b", other, "", "a", "one", 0))
    assert mac.held == [Held("bash", "2")]


def test_one_that_he_doesnt_come_back_from_is_held_for_good(
    mac: Versions, now: list[float], tmp_path: Path
) -> None:
    begin(mac)
    now[0] += BACK - 1
    assert mac.look() == []
    now[0] += 1
    [news] = mac.look()
    assert "libc6 2" in news and mac.look() == []
    after = Versions(tmp_path / "versions.json", lambda: now[0])
    held = (Held("libc6", "2"),)
    assert after.hear("r", said(Stage.WAITING, card="two")).held == held
    after.lift("libc6")
    assert after.hear("r", said(Stage.WAITING, card="two")).held == ()


def test_a_fresh_card_says_that_the_old_one_failed(mac: Versions) -> None:
    begin(mac)
    assert mac.hear("r", said(Stage.WAITING, card="two")).held == (Held("libc6", "2"),)
    assert "fresh card" in mac.look()[0]


@pytest.mark.parametrize("minutes", [2, 45])
def test_a_card_written_again_from_the_same_image_failed_too(
    minutes: int, mac: Versions, now: list[float]
) -> None:
    """It has the same number, but it doesn't remember having begun."""
    begin(mac)
    now[0] += minutes * 60
    before = mac.look()
    mac.hear("r", said(Stage.WAITING, card=""))  # before he knows anything himself
    assert mac.hear("r", said(Stage.WAITING)).held == (Held("libc6", "2"),)
    assert len(before + mac.look()) == 1
    mac.hear("r", said(Stage.FINE))
    assert mac.held and not mac.look()


def test_one_that_couldnt_be_installed_is_held(mac: Versions) -> None:
    begin(mac)
    assert mac.hear("r", said(Stage.TROUBLE, "a")).held


@pytest.mark.parametrize("stage", [Stage.READY, Stage.WAITING, Stage.FINE])
def test_one_that_never_began_isnt_held(
    stage: Stage, mac: Versions, now: list[float]
) -> None:
    mac.hear("r", said(Stage.STARTING, "a"))
    mac.hear("r", said(stage, "a" if stage is Stage.READY else ""))
    mac.hear("r", said(Stage.APPLYING, "a"))
    mac.hear("r", said(Stage.WAITING, "a"))  # he says that it was cut off too soon
    now[0] += BACK
    assert mac.look() == [] and mac.held == []


def test_one_that_was_only_slow_is_let_in_again(
    mac: Versions, now: list[float], tmp_path: Path
) -> None:
    begin(mac)
    now[0] += BACK
    assert mac.look() and mac.held
    after = Versions(tmp_path / "versions.json", lambda: now[0])
    after.hear("r", said(Stage.READY, REPAIR + "a"))
    after.hear("r", said(Stage.APPLYING, REPAIR + "a"))
    assert after.held and not after.look()
    assert after.hear("r", said(Stage.WAITING, last="a")).held == ()
    assert "back after all. Let in again: libc6 2" in after.look()[0]


@pytest.mark.parametrize("other", ["late", "trouble", "trouble first"])
def test_one_body_that_was_slow_doesnt_let_in_what_failed_on_another(
    other: str, mac: Versions, now: list[float], tmp_path: Path
) -> None:
    for body in ("r", "s"):
        mac.hear(body, said(Stage.APPLYING, "a"))
    if other == "trouble first":
        mac.hear("s", said(Stage.TROUBLE, "a"))
    now[0] += BACK
    mac.look()
    if other == "trouble":
        mac.hear("s", said(Stage.TROUBLE, "a"))
    after = Versions(tmp_path / "versions.json", lambda: now[0])
    assert after.hear("r", said(Stage.WAITING, last="a")).held
    if other == "late":
        assert not after.hear("s", said(Stage.WAITING, last="a")).held


def test_one_whose_beginning_the_mac_missed_isnt_let_in_by_a_new_card(
    mac: Versions, now: list[float]
) -> None:
    mac.hear("r", said(Stage.STARTING, "a"))
    now[0] += BACK
    assert mac.look()
    assert mac.hear("r", said(Stage.WAITING)).held and not mac.look()


def test_being_late_lifts_only_what_it_held_itself(
    mac: Versions, now: list[float]
) -> None:
    mac.hear("other", said(Stage.TROUBLE, "a"))
    mac.hear("r", said(Stage.APPLYING, "a"))
    now[0] += BACK
    mac.look()
    mac.hear("r", said(Stage.WAITING, last="a"))
    assert mac.held == [Held("libc6", "2")]


def test_the_owner_hears_once_of_a_failure_that_the_mac_had_no_note_of(
    mac: Versions,
) -> None:
    mac.hear("r", said(Stage.TROUBLE, "a"))
    assert "couldn't be updated" in mac.look()[0] and mac.held
    mac.lift("libc6")
    mac.hear("r", said(Stage.TROUBLE, "a"))  # it says so again after every start
    assert mac.look() == [] and mac.held == []
    begin(mac)
    mac.hear("r", said(Stage.TROUBLE, "a"))
    assert mac.look() and mac.held


def test_a_new_program_that_fails_is_reported_and_not_held(mac: Versions) -> None:
    his = (Package("robin", "v1", "v2"),)
    mac.hear("r", Update(Stage.TROUBLE, "a", his, "it can't start", "", "one", 0))
    assert "robin v2" in mac.look()[0] and mac.held == []


def test_what_failed_on_one_body_isnt_begun_on_another(mac: Versions) -> None:
    mac.hear("r", said(Stage.READY, "a"))
    mac.hear("other", said(Stage.TROUBLE, "a"))
    assert mac.hear("r", said(Stage.STARTING, "a")).noted == ""


def test_one_that_is_being_repaired_still_counts(
    mac: Versions, now: list[float]
) -> None:
    begin(mac)
    mac.hear("r", said(Stage.READY, REPAIR + "a"))
    mac.hear("r", said(Stage.STARTING, REPAIR + "a"))
    now[0] += BACK
    assert mac.look() and mac.held == [Held("libc6", "2")]


def test_one_that_has_waited_a_week_goes_in_as_soon_as_hes_asleep(
    mac: Versions, now: list[float]
) -> None:
    assert not mac.hear("r", said(Stage.READY, "a")).now
    now[0] += WAITED
    assert mac.hear("r", said(Stage.WAITING)).now  # after a start, say
    assert mac.hear("r", said(Stage.STARTING, "a")) == Updates((), True, "a")
    mac.hear("r", said(Stage.WAITING, last="a"))
    assert not mac.hear("r", said(Stage.WAITING, last="a")).now


def test_the_owner_hears_once_if_he_hasnt_looked_for_a_week(
    mac: Versions, now: list[float]
) -> None:
    mac.hear("r", said(Stage.WAITING))
    now[0] += LOOKED
    no = Update(Stage.WAITING, "", (), "the clock hasn't been set", "", "one", -1)
    mac.hear("r", no)
    [news] = mac.look()
    assert "hasn't looked" in news and "the clock" in news and mac.look() == []
    mac.hear("r", said(Stage.FINE))
    now[0] += LOOKED
    assert len(mac.look()) == 1


# ---- both halves together, for weeks ----


class Weeks:
    """His real rules and the Mac's, a second at a time or more. The installer looks
    once a day, and begins as soon as it may."""

    def __init__(self, tmp_path: Path) -> None:
        self.now = [1e6]
        self.world = World(seed=1)
        self.job = self.world.job
        self.mac = Versions(tmp_path / "v.json", lambda: self.now[0])
        self.u = Updating(self.job, lambda: self.now[0])
        self.light = True
        self.asleep = True
        self.began = 0
        self.told: list[str] = []

    def second(self, step: float = 1) -> None:
        for _ in range(3):
            self.now[0] += step / 3
            lit = self.light and self.u.light
            self.u.tick(self.asleep, True, lit, lit)
            if news := self.u.news():
                self.u.hear(self.mac.hear("r", news))
        self.told += self.mac.look()
        f = self.job.found
        if f and f.stage is Stage.READY and self.job.answers[-1].go == f.id:
            self.began += 1
            self.job.found = Found(Stage.APPLYING, f.id, f.packages, card="card-1")

    def look(self, finds: str = "") -> None:
        self.job.found = Found(card="card-1")
        self.second()
        if finds:
            self.job.offer(finds)
        else:
            self.job.found = Found(Stage.FINE, card="card-1")
        assert self.job.found
        self.job.found = replace(self.job.found, looked=self.now[0])
        self.second()


@pytest.fixture
def weeks(tmp_path: Path) -> Weeks:
    return Weeks(tmp_path)


def test_without_the_light_it_really_is_tried_again(weeks: Weeks) -> None:
    weeks.light = False
    weeks.look("a")
    for _ in range(700):
        weeks.second()
    assert not weeks.began
    weeks.light = True
    for _ in range(700):
        weeks.second()
    assert weeks.began == 1


def test_one_that_never_finds_ten_quiet_minutes_goes_in_after_a_week(
    weeks: Weeks,
) -> None:
    """He dozes off for a minute now and then, all week."""
    weeks.asleep = False
    for _ in range(7):
        weeks.look("a")
        for _ in range(24):
            for asleep in (True, False):
                weeks.asleep = asleep
                for _ in range(30):
                    weeks.second(0.5)
            weeks.second(3570)
        assert not weeks.began
    weeks.look("a")
    weeks.second(3600)
    weeks.asleep = True
    for _ in range(30):
        weeks.second()
    assert weeks.began == 1 and weeks.told == []


def test_a_month_in_which_he_looks_and_finds_nothing_isnt_news(weeks: Weeks) -> None:
    for _ in range(30):
        weeks.look()
        for _ in range(24):
            weeks.second(3600)
    assert weeks.told == []


def test_an_installer_that_hangs_is_noticed(weeks: Weeks) -> None:
    """His own program goes on saying the last thing that it heard."""
    weeks.look()
    for _ in range(8 * 24):
        weeks.second(3600)
    assert len(weeks.told) == 1 and "hasn't looked" in weeks.told[0]


def test_one_that_the_owner_lets_in_is_heard_of_without_reconnecting(
    weeks: Weeks,
) -> None:
    weeks.mac.hear("other", said(Stage.TROUBLE, "a"))
    weeks.look()
    assert weeks.job.answers[-1].held == (Held("libc6", "2"),)
    weeks.mac.lift("libc6")
    for _ in range(3):
        weeks.second(1800)
    assert weeks.job.answers[-1].held == ()


def test_one_that_may_begin_isnt_blamed_while_hes_awake(weeks: Weeks) -> None:
    """It has waited for more than a week, so only his being awake holds it up."""
    weeks.asleep = False
    weeks.look("a")
    for _ in range(9 * 24):
        weeks.second(3600)
        weeks.mac.hear("r", said(Stage.READY, "a"))  # as if it had looked again
    assert weeks.mac.held == [] and weeks.told == [] and not weeks.began
