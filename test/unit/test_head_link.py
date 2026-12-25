"""The messages between the Pi and the head, and what the Pi may conclude from them."""

import ctypes as C
import os
import random

import pytest
import serial
from head_sim import LIB, Head, Pi, cfg
from safety_sim import Robot

from robin import head_link, safety_link
from robin.head_link import (
    DARK,
    LIGHTS,
    Cause,
    Command,
    HeadLink,
    HeadProtocol,
    Joint,
    Rgb,
    Show,
    Sign,
    State,
    Status,
    pack,
)
from robin.safety_link import decode, encode

EARS, EYES = Sign.EARS, Sign.EYES


def read_command(packet: bytes) -> tuple[int, list[int]]:
    """What the C++ makes of it: how many good ones, and the last one's fields."""
    out = (C.c_int32 * 100)()
    good = LIB.link_command(packet, len(packet), out)
    return good, list(out)[:87]


# ---- the two languages ----


def test_the_board_reads_what_the_pi_writes() -> None:
    rnd = random.Random(1)
    for _ in range(300):
        lights = [
            (rnd.randrange(256), rnd.choice([0, 255]), rnd.randrange(256))
            for _ in range(LIGHTS)
        ]
        angle = [rnd.randrange(-32000, 32001) for _ in range(3)]
        speed = [rnd.randrange(65001) for _ in range(3)]
        c = Command(
            hold=rnd.random() < 0.5,
            rest=rnd.random() < 0.5,
            signs=Sign(rnd.randrange(16)),
            ack=rnd.randrange(256),
            angle=(angle[0] / 100, angle[1] / 100, angle[2] / 100),
            speed=(speed[0] / 100, speed[1] / 100, speed[2] / 100),
            brow=(rnd.randrange(-90, 91), rnd.randrange(-90, 91)),
            show=rnd.choice([Show.PICTURE, Show.UPDATING]),
            lights=lights,
        )
        seq = rnd.randrange(65536)
        good, fields = read_command(encode(pack(c, seq)))
        assert good == 1
        assert fields == [
            *(seq, c.hold, c.rest, c.signs, c.ack),
            *angle,
            *speed,
            *c.brow,
            c.show,
            *(x for light in lights for x in light),
            0,
        ]


def test_the_pi_reads_what_the_board_writes() -> None:
    rnd = random.Random(2)
    for _ in range(300):
        seq, causes, supply, last, rejected, bus = (
            rnd.randrange(65536) for _ in range(6)
        )
        uptime = rnd.randrange(2**31)
        state, event = rnd.randrange(3), rnd.randrange(256)
        joints = [rnd.randrange(6) for _ in range(3)]
        angle, current = (
            [rnd.randrange(-32768, 32768) for _ in range(3)] for _ in range(2)
        )
        hot, disturbed = ([rnd.randrange(256) for _ in range(3)] for _ in range(2))
        clipped, dimmed = rnd.random() < 0.5, rnd.random() < 0.5
        showing, signs = rnd.choice([0, 1, 255]), rnd.randrange(16)
        fields = [
            *(seq, uptime, state, event, causes),
            *(*joints, *angle, *current, *hot, *disturbed),
            *(clipped, dimmed, showing, signs, supply, last, rejected, bus),
        ]
        out = C.create_string_buffer(101)
        n = LIB.link_status((C.c_int32 * len(fields))(*fields), out)
        assert Status.parse(decode(out.raw[: n - 1]) or b"") == Status(
            seq,
            uptime,
            State(state),
            event,
            Cause(causes),
            tuple(Joint(j) for j in joints),
            tuple(a / 100 for a in angle),
            tuple(current),
            tuple(hot),
            tuple(disturbed),
            clipped,
            dimmed,
            Show(showing),
            Sign(signs),
            supply,
            last,
            rejected,
            bus,
        )


def test_the_sizes_are_the_ones_in_the_readme() -> None:
    assert len(pack(Command(), 1)) == 94
    head = Head()
    head.step(200)
    packet = head.read(4096).split(b"\0")[0]
    assert len(decode(packet) or b"") == 44


def test_neither_controller_acts_on_the_others_messages() -> None:
    to_wheels = safety_link.Protocol().command(200, 200)
    good, fields = read_command(to_wheels)
    assert good == 0 and fields[-1] == 1

    robot = Robot()
    robot.pi_alive = False
    head = HeadProtocol()
    for _ in range(50):
        robot.feed(head.command(Command(hold=True, signs=EARS)))
        robot.run(20)
    assert robot.state == safety_link.State.PARKED and not robot.contact

    from_head, from_wheels = Head(), Robot()
    from_head.step(200)
    from_wheels.run(200)
    assert safety_link.Protocol().feed(from_head.read(4096)) == []
    wheels_status = from_wheels.pi.status
    assert wheels_status is not None
    as_sent = bytes([2, safety_link.VERSION]) + bytes(42)
    assert head.feed(encode(as_sent)) == []


@pytest.mark.parametrize("at", [0, 1, 2, 5, 50, 93])
def test_a_damaged_or_foreign_command_is_dropped_and_counted(at: int) -> None:
    payload = bytearray(pack(Command(signs=EARS), 7))
    packet = bytearray(encode(bytes(payload)))
    packet[at + 1] ^= 0x10
    good, fields = read_command(bytes(packet))
    assert good == 0 and fields[-1] >= 1


def test_another_type_version_length_or_pattern_is_refused() -> None:
    payload = pack(Command(), 7)
    assert read_command(encode(payload))[0] == 1
    another_version = payload[:1] + bytes([head_link.VERSION + 1]) + payload[2:]
    another_type = b"\1" + payload[1:]
    unknown_pattern = payload[:21] + b"\x02" + payload[22:]
    # Its checksum is right, but in the place for a shorter message.
    too_long = payload + safety_link.crc16(payload).to_bytes(2, "little")
    for wrong in (
        another_version,
        another_type,
        unknown_pattern,
        too_long,
        payload[:-1],
    ):
        assert read_command(encode(wrong))[0] == 0


def test_the_board_recovers_from_noise() -> None:
    rnd = random.Random(3)
    pi = Pi()
    for _ in range(100):
        noise = [rnd.choice([0, 1, 95, rnd.randrange(256)]) for _ in range(300)]
        pi.head.write(bytes(noise))
        pi.head.step(30)
    pi.link.poll()
    assert pi.link.status and pi.link.status.showing == Show.OWN_FACE
    assert pi.link.status.rejected > 100
    pi.show(Command(signs=EARS))
    assert pi.link.confirmed(EARS)


def test_a_lossy_wire_costs_nothing_lasting() -> None:
    pi = Pi(lose=0.002, garble=0.002, seed=5)
    lit = [bool(any(light[16])) for light in pi.watch(Command(signs=EARS), 20_000)]
    assert all(lit[20:])
    assert pi.link.status and pi.link.status.rejected > 10


def test_only_the_board_chooses_its_own_face() -> None:
    with pytest.raises(ValueError):
        pack(Command(show=Show.OWN_FACE), 1)
    with pytest.raises(ValueError):
        pack(Command(lights=DARK[:-1]), 1)


# ---- may the Pi send sound and pictures? ----


def test_a_sign_is_confirmed_only_once_the_lights_were_sent_it() -> None:
    pi = Pi()
    pi.show(Command(), 1000)
    confirmed_at = lit_at = None
    for i, lights in enumerate(pi.watch(Command(signs=EARS), 400)):
        if lit_at is None and any(lights[16]):
            lit_at = i
        if confirmed_at is None and pi.link.confirmed(EARS):
            confirmed_at = i
    assert lit_at is not None and confirmed_at is not None
    assert lit_at <= confirmed_at <= 15


def test_one_sign_doesnt_confirm_another() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS))
    assert pi.link.confirmed(EARS)
    assert not pi.link.confirmed(EYES) and not pi.link.confirmed(EARS | EYES)
    assert not pi.link.confirmed(Sign(0))
    pi.show(Command(signs=EYES))
    assert pi.link.status and pi.link.status.signs == EYES


def test_half_of_what_was_asked_for_is_not_enough() -> None:
    pi = HeadProtocol(first=1)
    pi.command(Command(signs=EARS | EYES))
    fields = [1, 50, 1, 0, 0, *[0] * 15, 0, 0, Show.PICTURE, EARS, 0, 1, 0, 0]
    out = C.create_string_buffer(101)
    n = LIB.link_status((C.c_int32 * len(fields))(*fields), out)
    assert pi.feed(out.raw[:n])
    assert pi.confirmed(EARS) and not pi.confirmed(EARS | EYES)


@pytest.mark.parametrize("cut", ["cut_to_pi", "cut_to_board", "board_dead"])
def test_confirmation_ends_when_the_wire_or_the_board_does(cut: str) -> None:
    pi = Pi()
    pi.show(Command(signs=EARS | EYES))
    assert pi.link.confirmed(EARS | EYES)
    pi.head.set(cut)
    lost = [
        not pi.link.confirmed(EARS) for _ in pi.watch(Command(signs=EARS | EYES), 1000)
    ]
    assert all(lost[int(head_link.FRESH * 100) + 1 :])


def test_a_restarted_board_has_to_confirm_again() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS))
    pi.head.set("watchdog_restart")
    pi.sending = False
    pi.show(Command(), 100)
    assert not pi.link.confirmed(EARS)
    pi.sending = True
    pi.show(Command(signs=EARS))
    assert pi.link.confirmed(EARS)


def test_an_old_answer_doesnt_confirm_a_new_request() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS))
    pi.link.command(Command())  # dropped, and asked for again at once
    pi.link.command(Command(signs=EARS))
    assert pi.link.status and pi.link.status.signs == EARS
    assert not pi.link.confirmed(EARS)


def test_a_sign_stays_confirmed_for_hours() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS))
    for _ in range(70_000):  # more than the counter holds. 47 minutes of commands
        pi.link.send(Command(signs=EARS))
        pi.head.step(10)
        assert pi.link.confirmed(EARS)


def test_an_answer_that_waited_unread_proves_nothing() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS))
    pi.head.step(100)  # statuses arrive, but the Pi's program has stalled
    pi.head.set("board_dead")
    pi.head.step(3000)
    assert pi.link.poll()
    assert not pi.link.confirmed(EARS)


def test_an_answer_read_before_a_command_was_sent_proves_nothing() -> None:
    """The Pi's program restarts, reads one answer to its old self, and then the wire
    breaks. In time its own count comes round to that number."""
    head = Head()
    before = HeadLink(head, head.clock, first=1)
    for _ in range(20):
        before.send(Command(signs=EARS))
        head.step(40)
    head.step(60)
    after = HeadLink(head, head.clock, first=1)
    assert after.poll()[-1].last_command == 20
    head.set("cut_to_pi")
    head.set("cut_to_board")
    for _ in range(40):
        after.send(Command(signs=EARS))
        assert not after.confirmed(EARS)
        head.step(40)


def test_each_program_counts_from_a_number_of_its_own() -> None:
    """Or the board's answers to the one before could pass for answers to this one,
    if the board isn't hearing it."""
    firsts: set[int] = set()
    for _ in range(20):
        _, fields = read_command(HeadProtocol().command(Command()))
        firsts.add(fields[0])
    assert len(firsts) > 15


def test_an_answer_from_before_an_update_doesnt_confirm_a_sign_after_it() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS))
    assert pi.link.confirmed(EARS)
    pi.link.command(Command(signs=EARS, show=Show.UPDATING))
    pi.link.command(Command(signs=EARS))
    assert not pi.link.confirmed(EARS)


# ---- updating, don't switch off ----


def middle(lights: list[Rgb]) -> list[int]:
    return [i for i, light in enumerate(lights[16:]) if any(light)]


def test_a_second_program_cant_open_the_port() -> None:
    ours, theirs = os.openpty()
    try:
        first = head_link.HeadLink.open(os.ttyname(theirs))
        with pytest.raises(serial.SerialException, match="exclusively"):
            head_link.HeadLink.open(os.ttyname(theirs))
        first.send(Command())  # and the first is none the worse
        assert os.read(ours, 200)
    finally:
        os.close(ours)
        os.close(theirs)


def test_updating_sweeps_and_is_confirmed() -> None:
    pi = Pi()
    pi.show(Command(signs=EARS | EYES), 1000)
    pi.show(Command(show=Show.UPDATING, signs=EARS | EYES))
    assert pi.link.updating
    assert not pi.link.confirmed(EARS) and not pi.link.confirmed(EYES)
    seen = [
        lights for lights in pi.watch(Command(show=Show.UPDATING), cfg("draw_every"))
    ]
    seen += list(pi.watch(Command(show=Show.UPDATING), 2000))
    places = [middle(lights) for lights in seen]
    assert all(len(p) == 1 for p in places)
    order = [p[0] for p in places]
    assert set(order) == set(range(8))
    assert all(abs(a - b) <= 1 for a, b in zip(order, order[1:], strict=False))
    assert all(not any(light) for lights in seen for light in lights[:16])


def test_updating_outlasts_the_pi_and_a_restart_but_not_30_minutes() -> None:
    pi = Pi()
    pi.show(Command(show=Show.UPDATING))
    minute = 60_000
    pi.sending = False
    pi.head.step(20 * minute)
    pi.head.discard()
    pi.show(Command(), 100)
    assert pi.link.status and pi.link.status.showing == Show.UPDATING
    assert pi.link.status.state == State.NO_PI
    pi.head.set("watchdog_restart")
    pi.head.step(9 * minute)
    pi.head.discard()
    pi.show(Command(), 100)
    assert pi.link.status.showing == Show.UPDATING
    pi.head.step(minute)
    pi.head.discard()
    pi.show(Command(), 100)
    assert pi.link.status.showing == Show.OWN_FACE
    pi.head.set("watchdog_restart")
    pi.show(Command(), 100)
    assert pi.link.status.showing == Show.OWN_FACE
    pi.sending = True
    pi.show(Command(signs=EARS))
    assert pi.link.confirmed(EARS)
    pi.show(Command(show=Show.UPDATING))
    assert pi.link.updating


@pytest.mark.parametrize("away", [25, 45])
def test_a_pi_that_comes_back_updating_gets_its_full_time(away: int) -> None:
    minute = 60_000
    pi = Pi()
    pi.show(Command(show=Show.UPDATING))
    pi.head.step(away * minute)
    pi.head.discard()
    pi.show(Command(show=Show.UPDATING))
    assert pi.link.updating
    pi.head.step(20 * minute)
    pi.head.discard()
    pi.sending = False
    pi.show(Command(), 100)
    assert pi.link.status and pi.link.status.showing == Show.UPDATING


def test_asking_steadily_doesnt_extend_the_time() -> None:
    pi = Pi()
    for i in range(31 * 60 * 5):  # every 200 ms for 31 minutes
        pi.link.send(Command(show=Show.UPDATING))
        pi.head.step(200)
        if i == 29 * 60 * 5:
            assert pi.link.status and pi.link.status.showing == Show.UPDATING
    assert pi.link.status and pi.link.status.showing == Show.OWN_FACE


def test_a_good_command_ends_updating_and_a_power_cut_forgets_it() -> None:
    pi = Pi()
    pi.show(Command(show=Show.UPDATING))
    pi.show(Command())
    assert pi.link.status and pi.link.status.showing == Show.PICTURE
    pi.show(Command(show=Show.UPDATING))
    pi.sending = False
    pi.head.set("power_cycle")
    pi.show(Command(), 100)
    assert pi.link.status.showing == Show.OWN_FACE
