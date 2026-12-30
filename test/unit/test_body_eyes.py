"""His two cameras, with a pretend Linux. In real time, because threads do the work."""

import time
from collections.abc import Callable, Iterator
from itertools import pairwise
from statistics import median

import pytest
from body_sim import World
from fake_cameras import LooseEyes, PretendCamera, PretendLinux, shows
from fake_pictures import BLOCKS, Look, look, picture

from robin.body.eyes import AGAIN, LENSES, STALL, Finder, whole
from robin.body.gate import Picture
from robin.body.v4l2 import Camera, sizes
from robin.body.wire import Eye, Eyes, Still
from robin.head_link import Sign


@pytest.fixture
def eyes() -> Iterator[LooseEyes]:
    e = LooseEyes()
    until(lambda: not e.missing())
    yield e
    e.close()
    assert not e.running and not e.linux.open_files()


def until(what: Callable[[], object], seconds: float = 5) -> None:
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end
        time.sleep(0.002)


def collect(eyes: LooseEyes, seconds: float) -> list[Picture]:
    found: list[Picture] = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        found += eyes.read()
        time.sleep(0.005)
    return found


def test_each_eye_is_known_by_what_it_can_do_not_by_its_number() -> None:
    e = LooseEyes()
    e.pulled = True
    e.linux.plug(e.linux.left, 0)  # the other way round
    e.linux.plug(e.linux.right, 6)
    until(lambda: not e.missing())
    e.watch(Eye.LEFT)
    until(e.read)
    assert e.linux.left.streaming and not e.linux.right.streaming
    e.watch(Eye.RIGHT)
    until(e.read)
    assert e.linux.right.streaming and not e.linux.left.streaming
    e.close()


def test_a_camera_that_is_neither_is_left_alone(eyes: LooseEyes) -> None:
    linux = eyes.linux
    stranger = PretendCamera({(640, 480), (1920, 1080)})
    linux.unplug(linux.right)
    linux.plug(stranger, 0)
    until(lambda: stranger.asked and eyes.missing() == {Eye.RIGHT})
    eyes.watch(Eye.RIGHT)
    time.sleep(AGAIN + 0.3)
    assert not stranger.sizes
    assert stranger.asked == 2  # once for each of its entries, however often he looks
    assert sizes(linux, "/dev/video0") == stranger.able
    assert sizes(linux, "/dev/video1") == set()  # only notes about pictures


def test_video_is_ten_a_second_and_never_looks_younger_than_it_is(
    eyes: LooseEyes,
) -> None:
    eyes.watch(Eye.RIGHT)
    until(eyes.read)
    found = collect(eyes, 1.5)
    assert len(found) <= 17
    # This Mac may be busy and miss some, so go by what's usual between two.
    between = [b.taken - a.taken for a, b in pairwise(found)]
    assert 0.08 < median(between) < 0.15
    for p in found:
        when, size, _ = shows(p.jpeg)
        assert size == (1920, 1080) and p.eye is Eye.RIGHT and not p.still
        assert when - 0.1 < p.taken <= when
        assert p.jpeg.endswith(b"\xff\xd9")  # and not what came after


@pytest.mark.parametrize(("eye", "middle"), [(Eye.RIGHT, "red"), (Eye.LEFT, "blue")])
def test_what_a_pretend_eye_sees_can_be_looked_at(
    eye: Eye, middle: str, eyes: LooseEyes
) -> None:
    """For tests of all of him: which eye it was, and which picture."""
    eyes.watch(eye)
    until(eyes.read)
    first, second = [look(p.jpeg) for p in collect(eyes, 0.4)][:2]
    assert first.middle == second.middle == middle
    assert 0 < first.count < second.count
    eyes.still(eye)
    found: list[Picture] = []
    until(lambda: found.extend(p for p in eyes.read() if p.still) or found)
    assert look(found[0].jpeg).middle == middle
    assert look(found[0].jpeg).count > second.count


@pytest.mark.parametrize("count", [1, 2, 0b1010_1010_1010_1010, 2**BLOCKS - 1])
def test_the_count_is_in_the_picture(count: int) -> None:
    for size in LENSES[Eye.LEFT].video, LENSES[Eye.LEFT].still:
        assert look(picture(size, "blue", count)) == Look("blue", count)


def test_a_covered_eye_sees_black_and_a_frozen_one_the_same_again(
    eyes: LooseEyes,
) -> None:
    right = eyes.linux.right
    eyes.watch(Eye.RIGHT)
    until(eyes.read)

    def after(seconds: float = 0.4) -> set[Look]:
        collect(eyes, 0.2)  # what was on its way
        return {look(p.jpeg) for p in collect(eyes, seconds)}

    right.covered = True
    assert after() == {Look("black", 0)}
    right.covered, right.frozen = False, True
    [same] = after()
    eyes.still(Eye.RIGHT)
    found: list[Picture] = []
    until(lambda: found.extend(p for p in eyes.read() if p.still) or found)
    assert look(found[0].jpeg) == same and same.middle == "red"
    assert not eyes.missing(), "nothing that the Pi could notice"
    right.frozen = False
    assert len(after()) > 1


def test_a_time_in_the_future_is_not_believed(eyes: LooseEyes) -> None:
    eyes.linux.right.ahead = 5
    eyes.watch(Eye.RIGHT)
    until(lambda: eyes.linux.right.streaming)
    found = collect(eyes, 0.5)
    assert found
    assert all(p.taken <= time.monotonic() - 0.1 for p in found)


def test_only_the_newest_picture_is_kept(eyes: LooseEyes) -> None:
    right = eyes.linux.right
    eyes.watch(Eye.RIGHT)
    until(lambda: right.count > 20)
    made = right.count
    [p] = eyes.read()
    # Every third is taken, and four fit in the camera.
    assert shows(p.jpeg)[2] > made - 10


def test_a_camera_runs_only_while_its_eye_is_open(eyes: LooseEyes) -> None:
    assert not eyes.running and not eyes.linux.open_files()
    eyes.watch(Eye.RIGHT)
    until(lambda: eyes.linux.right.streaming)
    time.sleep(0.3)
    eyes.watch(None)
    until(lambda: not eyes.running, 1)
    assert not eyes.linux.open_files()
    assert eyes.read() == []


def test_a_picture_left_in_the_camera_from_last_time_is_thrown_away(
    eyes: LooseEyes,
) -> None:
    """It gets a new time stamp when it's handed over, so the gate couldn't tell."""
    for _ in range(3):
        eyes.watch(Eye.RIGHT)
        begun = time.monotonic()
        for p in collect(eyes, 0.5):
            assert shows(p.jpeg)[0] > begun
        eyes.watch(None)
        until(lambda: not eyes.running)
        assert eyes.linux.right.leftover


@pytest.mark.parametrize("eye", list(Eye))
def test_a_still_is_full_size_and_waits_until_the_camera_has_settled(
    eyes: LooseEyes, eye: Eye
) -> None:
    eyes.watch(eye)
    until(eyes.read)
    asked = time.monotonic()
    eyes.still(eye)
    found: list[Picture] = []
    until(lambda: found.extend(p for p in eyes.read() if p.still) or found)
    [p] = found
    when, size, _ = shows(p.jpeg)
    assert size == LENSES[eye].still and p.eye is eye
    assert when >= p.taken >= asked + LENSES[eye].settle - 0.15
    assert eyes.linux.left.focused is (eye is Eye.LEFT)
    # And then it's video again, by itself.
    until(eyes.read)
    camera = eyes.linux.left if eye is Eye.LEFT else eyes.linux.right
    assert camera.sizes == [(1920, 1080), LENSES[eye].still, (1920, 1080)]


def test_a_camera_settles_only_once_it_can_see(eyes: LooseEyes) -> None:
    eyes.linux.right.slow = 1.0
    eyes.still(Eye.RIGHT)
    until(lambda: eyes.linux.right.streaming)
    until(lambda: not eyes.running)
    [p] = eyes.read()
    assert shows(p.jpeg)[2] >= LENSES[Eye.RIGHT].settle * 30 * 0.8  # its number


def test_a_camera_that_fails_to_say_what_it_can_do_is_asked_again() -> None:
    linux = PretendLinux()
    linux.left.unsure = 1
    finder = Finder(linux)
    with pytest.raises(OSError):
        finder.find(Eye.LEFT)
    assert finder.find(Eye.LEFT) == "/dev/video2"


def test_giving_up_a_still_closes_the_camera_at_once(eyes: LooseEyes) -> None:
    eyes.still(Eye.LEFT)
    until(lambda: eyes.linux.left.streaming)
    eyes.give_up()  # it's still focusing, and would be for the whole of `settle`
    until(lambda: not eyes.running, LENSES[Eye.LEFT].settle - 0.3)
    assert collect(eyes, 0.3) == []


def test_a_still_is_never_lost_and_never_given_once_given_up(eyes: LooseEyes) -> None:
    eyes.still(Eye.RIGHT)
    until(lambda: eyes.linux.right.streaming)
    until(lambda: not eyes.running)  # it has been taken
    time.sleep(0.3)
    [p] = eyes.read()
    assert p.still
    eyes.still(Eye.RIGHT)
    until(lambda: eyes.linux.right.streaming)
    until(lambda: not eyes.running)
    eyes.give_up()
    assert eyes.read() == []


def test_an_unplugged_camera_is_missed_and_found_again(eyes: LooseEyes) -> None:
    eyes.watch(Eye.RIGHT)
    until(eyes.read)
    eyes.linux.unplug(eyes.linux.right)
    until(lambda: eyes.missing() == {Eye.RIGHT})
    assert not eyes.linux.open_files()
    eyes.linux.plug(eyes.linux.right, 8)
    until(lambda: not eyes.missing())
    eyes.read()
    until(eyes.read)  # still wanted, so it's open again


def test_one_that_goes_while_nobody_is_watching_is_missed_too(eyes: LooseEyes) -> None:
    eyes.linux.unplug(eyes.linux.left)
    until(lambda: eyes.missing() == {Eye.LEFT})


def test_a_camera_without_good_pictures_has_gone() -> None:
    """Three at once, one with each fault, because noticing takes a while."""
    three = {fault: LooseEyes() for fault in ("stalled", "damaged", "torn")}
    for fault, eyes in three.items():
        eyes.watch(Eye.RIGHT)
        until(eyes.read)
        setattr(eyes.linux.right, fault, True)
    for eyes in three.values():
        # Good ones may still be on their way, and for longer on a busy machine.
        end = last = time.monotonic()
        while time.monotonic() < min(last + 0.1, end + 5):
            if eyes.read():
                last = time.monotonic()
            time.sleep(0.005)
    time.sleep(STALL - 0.8)
    for fault, eyes in three.items():
        assert eyes.read() == [], fault
    for fault, eyes in three.items():
        until(lambda e=eyes: e.missing() == {Eye.RIGHT})
        assert not eyes.running
        setattr(eyes.linux.right, fault, False)
    for eyes in three.values():
        until(eyes.read)
        eyes.close()


def test_one_that_is_slow_to_start_is_waited_for(eyes: LooseEyes) -> None:
    eyes.linux.right.slow = 1.0
    eyes.watch(Eye.RIGHT)
    until(eyes.read)
    assert not eyes.missing()


def test_a_camera_that_makes_another_size_or_keeps_another_clock_is_refused() -> None:
    linux = PretendLinux()
    linux.right.smaller = True
    with pytest.raises(OSError, match="3840 x 2160"):
        Camera(linux, "/dev/video0", (3840, 2160))
    assert not linux.open_files()
    linux.right.smaller, linux.right.other_clock = False, True
    camera = Camera(linux, "/dev/video0", (1920, 1080))
    with pytest.raises(OSError, match="clock"):
        camera.frame(1)
    camera.close()
    assert not linux.open_files()


def test_what_is_not_a_whole_jpeg_is_nothing() -> None:
    good = b"\xff\xd8 something \xff\xd9"
    assert whole(good) == whole(good + bytes(9)) == good
    assert whole(good[2:]) == whole(good[:-1]) == whole(b"") == b""


# ---- the way out, on the made-up clock ----


def test_a_good_link_carries_all_the_video_that_the_cameras_make() -> None:
    """32 KB at each tick would be 26 Mbit/s at most, and these are 32."""
    w = World()
    w.wake()
    w.cameras.size = 400_000
    w.net.up = 12_500  # bytes a ms: 100 Mbit/s
    w.net.delay = 1
    w.mac.say(Eyes(Eye.RIGHT))
    w.mac.staying = True
    w.run(1000)
    before = len(w.got(Picture))
    w.run(2000)
    assert len(w.got(Picture)) - before >= 19
    assert not w.wrong


def test_a_still_as_big_as_real_ones_keeps_its_light_until_it_has_gone() -> None:
    w = World()
    w.wake()
    w.cameras.size = 500_000  # and a still is ten times that
    w.mac.staying = True
    w.mac.say(Still(Eye.LEFT))
    w.run(400)
    while not w.got(Picture):
        w.step()
        assert Sign.STILL_LEFT in w.visible or w.ms < 1500
        assert w.ms < 12_000
    w.run(500)
    assert Sign.STILL_LEFT not in w.visible
    assert not w.wrong
