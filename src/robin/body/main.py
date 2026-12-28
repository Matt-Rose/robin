"""Joins the parts: one loop, every 10 ms, that makes every decision.

The devices are handed in, so that the simulator can use the same program. The real ones
are in sound.py and wake.py. The cameras come with work order 24.
"""

import math
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from enum import IntFlag
from typing import Protocol as Interface

from robin.body.attention import Attention, State
from robin.body.battery import Battery
from robin.body.face import Face, Trouble as Shown
from robin.body.gate import Deadman, Dial, Gate, Picture
from robin.body.goodbye import Goodbye, NoPower, Power
from robin.body.health import Judge, Reading
from robin.body.neck import Neck
from robin.body.reins import LASTS, Reins
from robin.body.shape import MM
from robin.body.symptoms import (
    BEHIND_HEAD,
    CHIP,
    EYE,
    HEAD as HEAD_PART,
    MICROPHONES,
    RIBBON,
    STARTING,
    Found,
    Safety,
    Symptoms,
    look_at_neck,
)
from robin.body.update import Job, NoJob, Updating
from robin.body.voice import Mouth, Speaker
from robin.body.wire import (
    DARK,
    Allow,
    Arm,
    Asleep,
    Claude,
    Clear,
    Counted,
    Drive,
    Driving,
    Eye,
    Eyes,
    Health,
    Hush,
    Look,
    Move,
    NoStill,
    Open,
    Permit,
    Pose,
    Sleep,
    Slice,
    Sound,
    Speak,
    SpeakEnd,
    Stay,
    Step,
    Still,
    Updates,
    Voice,
    Wheels,
    Wish,
    Woken,
)
from robin.head_link import (
    Command,
    HeadLink,
    Joint,
    Show,
    Sign,
    State as Head,
    Status,
)
from robin.safety_link import Battery as Level, Hazard, State as Safe, Status as Pico

TICK = 0.01  # s
SOON = 0.002  # s, while a picture waits. See between()
COMMAND = 0.04  # s between commands to the head
LISTEN = 0.3  # s to hear what the head shows, before it's told anything
REOPEN = 0.5  # s between tries to find the head again
HEAD = 1.0  # s without the head hearing and answering, before the Mac is told
AWAY = 10.0  # s to show that he can't reach the Mac
POSE = 0.2  # s between two messages about where the head is, at least
TURNED = 0.5  # degrees. Less isn't worth a message
PERMIT = 0.05  # s between two for drive.py. Each lasts LASTS, in case this one dies
CLAUDE = 900.0  # s that what the Mac said of Claude is believed
ROLLING, STANDING = 0.05, 0.5  # s between two messages about his wheels
MOVING = 5.0  # mm/s. Slower is standing still
STILL = 10.0  # s from asking for a still to giving up


@dataclass(frozen=True)
class Heard:
    sound: list[Sound] = field(default_factory=list[Sound])
    speech: bool = False  # is somebody speaking? The sound chip's own opinion
    name: float | None = None  # when somebody finished saying his name
    direction: float | None = None  # where that came from
    score: float = 0
    chip: bool = True  # does the sound chip answer?
    flat: bool = False  # perfect silence: the board is there, its microphones aren't


class Microphones(Interface):
    def read(self, awake: bool, /) -> Heard | None: ...  # None: they've gone


class Cameras(Interface):
    def watch(self, eye: Eye | None, /) -> None: ...  # the others are closed
    def still(self, eye: Eye, /) -> None: ...
    def give_up(self) -> None: ...  # stop taking a still, and close that camera
    def read(self) -> list[Picture]: ...
    def missing(self) -> set[Eye]: ...


class Body:
    def __init__(
        self,
        name: str,
        program: str,
        open_head: Callable[[], HeadLink],
        microphones: Microphones,
        cameras: Cameras,
        speaker: Speaker,
        dial: Dial,
        job: Job | None = None,
        open_safety: Callable[[], Reins] | None = None,
        clock: Callable[[], float] = time.monotonic,
        seed: int | None = None,
        starting: float = STARTING,
        power: Power | None = None,
        lines: Mapping[Step, bytes] | None = None,
        battery_out: int = 1,
        online: Callable[[], bool] = lambda: True,
        health: Callable[[], Reading] | None = None,
    ) -> None:
        """`seed` is for blinks and the like, for a test that has to repeat. `starting`:
        for how long nothing is said to be wrong, while the devices are being opened.
        `lines`: recordings of what he says at a step of his battery, for when the Mac
        can't be reached. `battery_out`: as Battery's `out`. `online`: has he
        joined the Wi-Fi? `health`: how the Pi itself is, where there is one."""
        self._clock = clock
        self._open_head = open_head
        self._microphones = microphones
        self._cameras = cameras
        self._link: HeadLink | None = None
        self._status: Status | None = None
        self._head_at = clock()  # when it last heard and answered
        self._reopen_at = self._opened = 0.0
        self._command_at = 0.0
        self._asked = Sign(0)
        self.attention = Attention(clock)
        self.gate = Gate(name, program, self.attention, self.showing, dial, clock)
        self._video: Eye | None = None
        self._still: Eye | None = None
        self._still_at = self._still_from = 0.0
        self._still_taking = self._still_offered = False
        self._offered = 0.0  # when the last sound given to the gate was taken
        self._shut = 0
        self._wants = False  # has the Mac just asked him to move?
        self._heard = Heard()  # the last time that somebody said his name
        self._told = State.ASLEEP, 0, Sign(0)
        self._safety = Safety(open_safety, clock)
        self._symptoms = Symptoms(clock, starting)
        self.battery = Battery(clock, battery_out, open_safety is not None)
        self._goodbye = Goodbye(power or NoPower(), clock)
        self._lines = lines or {}
        self._was_connected = False
        self._face = Face(random.Random(seed))
        self._neck = Neck(clock)
        self._mouth = Mouth(speaker, clock)
        self._shown: Shown | None = None  # what he shows without being asked
        self._updating = Updating(job or NoJob(), clock)
        self._away_until = -math.inf
        self._pose: Pose | None = None  # the last that the Mac was told
        self._pose_at = -math.inf
        self._online = online
        self._health, self._judge = health, Judge(clock)
        self._allowed = False  # to drive, by an adult
        self._claude: Health | None = None
        self._claude_until = 0.0
        self._orders: list[Driving] = []  # for drive.py, after what may be new above
        self._waits = ""  # why he may not drive now. "": he may
        self._permit_at = self._wheels_at = -math.inf
        self._wheels: Wheels | None = None  # the last that the Mac was told

    def showing(self, signs: Sign) -> bool:
        """Can people see all of these lights, at this moment?"""
        return self._link is not None and self._link.confirmed(signs)

    def tick(self) -> None:
        now = self._clock()
        self._hear_the_head(now)
        for m in self.gate.receive():
            self._obey(m, now)
        if not self.gate.calling:
            self._mouth.alone()
        self._mouth.tick()
        found = Found()
        self._listen(now, found)
        if self.gate.connected:
            self._away_until = -math.inf
        else:
            if self.attention.state is not State.ASLEEP or self.attention.out:
                self._away_until = now + AWAY
            self.attention.rest("the Mac has gone")
        if self._link is None:
            self.attention.rest("head")
        if self._link is None or now - self._head_at > HEAD:
            found.there.add((HEAD_PART, "", "no answer"))
            found.unsure |= BEHIND_HEAD
        elif self._status:
            look_at_neck(self._status, found)
        self._safety.look(found)
        self._watch_the_battery()
        self._look_at_the_pi(found)
        self.attention.tick(self.showing(Sign.EARS))
        self._go_out(now)
        self._updating.tick(
            self.attention.state is State.ASLEEP
            and not self.attention.out
            and not self.gate.holding
            and self.battery.may_update,
            self.gate.connected,
            self._head_shows() == Show.UPDATING,
            self._link is not None and self._link.updating,
        )
        self._look(now, found)
        self._permit(now)
        self._shown = None
        if found.there & {(MICROPHONES, "", "gone"), (RIBBON, "", "flat")}:
            self._shown = Shown.DEAF
        elif now < self._away_until:
            self._shown = Shown.AWAY
        self._symptoms.tick(found, self.gate.connected)
        self._tell()
        self._tell_pose(now)
        self._tell_wheels(now)
        if self.gate.connected:
            for said in self._mouth.news():
                self.gate.tell(said)
            if update := self._updating.news():
                self.gate.tell(update)
            if trouble := self._symptoms.news(self._safety):
                self.gate.tell(trouble)
            if charge := self.battery.news():
                self.gate.tell(charge)
            for reading in self._safety.around:
                # Closing his eyes waits for what's on its way, so nothing may follow
                awake = self.attention.state is State.AWAKE
                if self._video or awake and not isinstance(reading, Slice):
                    self.gate.sense(reading)
        self.gate.flush()
        self._command(now)

    def _look_at_the_pi(self, found: Found) -> None:
        if self._health is None:
            return
        r, s = self._health(), self._safety.status
        self.gate.signal = r.signal
        flat = s is not None and s.battery in (Level.LOW, Level.EMPTY)
        self._judge.look(r, self.gate.trip, flat or self.battery.low, found)

    def _watch_the_battery(self) -> None:
        was = self.battery.low
        self.battery.tick(self._safety.status)
        if self.battery.low and not (was or self.battery.leaving):
            if not self.gate.connected and not self.battery.charging:
                self._mouth.say(self._lines.get(Step.PARKED, b""))
        joints = self._status.joints if self._status else ()
        self._goodbye.tick(
            self.battery.leaving,
            self.gate.connected,
            self._mouth.busy,
            self._mouth.said,
            all(j is Joint.LIMP for j in joints),
            self._updating.busy,
            lambda: self._mouth.say(self._lines.get(Step.SLEEP, b"")),
        )
        if self._goodbye.over:
            self.attention.rest("battery")

    # ---- his wheels ----

    def _against(self) -> str:
        """What speaks against driving, apart from his eyes."""
        if not self._safety.answers:
            return "the safety controller doesn't answer"
        if self._updating.busy:
            return "an update is going in"
        if not self.battery.may_drive:
            return "his battery"
        return "" if self._allowed else "no adult has allowed it"

    def _why_not(self) -> str:
        """Why he may not drive. It's asked all the time that he does, too."""
        if why := self._against():
            return why
        if not self.attention.looking:
            return "he's asleep"
        return "" if self.showing(Sign.EYES) else DARK

    def _go_out(self, now: float) -> None:
        """Somebody needn't have talked to him, if the Mac wants him to go somewhere.
        He only gets his cameras for it here. _permit() still wants his eyes lit."""
        wants, self._wants = self._wants, False
        s = self._safety.status
        head = self._link is not None and now - self._head_at <= HEAD
        may = head and self.gate.connected and not self._against()
        state = s.state if s else Safe.STOPPED
        speed = max(map(abs, s.measured)) if s else 0
        self.attention.wheels(
            may,
            asked=wants and state is not Safe.STOPPED,
            moving=speed > MOVING,
        )

    def _permit(self, now: float) -> None:
        was, self._waits = self._waits, self._why_not()
        orders, self._orders = self._orders, []
        link = self._safety.link
        if link is None:
            return
        if now >= self._permit_at or self._waits != was:
            self._send_permit(link, now)
        for m in orders:
            link.say(m)

    def _send_permit(self, link: Reins, now: float) -> None:
        self._permit_at = now + PERMIT
        reached = self.gate.connected
        link.say(
            Permit(
                0 if self._waits else now + LASTS,
                Health.OK if reached or self._online() else Health.DOWN,
                Health.OK if reached else Health.DOWN,
                self._claude if now < self._claude_until else None,
            )
        )

    def _tell_wheels(self, now: float) -> None:
        s = self._safety.status
        if s is None or not self.gate.connected:
            self._wheels = None
            return
        new, old = _wheels(s, self._safety.at, self._waits), self._wheels
        if old and _standing(old) == _standing(new):
            rolling = s.state in (Safe.ARMING, Safe.RUN)
            pause = ROLLING if rolling else STANDING
            # Without news from the safety controller there's nothing to tell.
            if new.at == old.at or now < self._wheels_at + pause:
                return
        self._wheels, self._wheels_at = new, now
        self.gate.tell(new)

    # ---- the head ----

    def _hear_the_head(self, now: float) -> None:
        try:
            if self._link is None and now >= self._reopen_at:
                self._reopen_at = now + REOPEN
                self._link, self._opened = self._open_head(), now
            if self._link:
                self._link.poll()
                # A pulled wire is only silence. If it's the other wire, the head
                # answers, but says that it can't hear.
                s = self._link.status
                if s and s is not self._status and s.state is not Head.NO_PI:
                    self._status, self._head_at = s, now
        except OSError:  # serial's errors are OSErrors
            self._link = None

    def _head_shows(self) -> int | None:
        s = self._link.status if self._link else None
        return s.showing if s else None

    def _signs(self) -> Sign:
        signs = self.gate.holding
        if self.attention.state is not State.ASLEEP:
            signs |= Sign.EARS
        if self._video:
            signs |= Sign.EYES
        if self._still:
            signs |= _still_sign(self._still)
        return signs

    def _command(self, now: float) -> None:
        signs = self._signs()
        heard = now - self._head_at <= HEAD
        neck = self._neck.tick(
            self._status if heard else None,
            self.attention.looking,
            self.gate.connected,
            self._goodbye.over,
        )
        if self._link is None or now < self._command_at and signs == self._asked:
            return
        if self._head_shows() is None and now < self._opened + LISTEN:
            return  # it may still show the updating light from before a restart
        self._command_at, self._asked = now + COMMAND, signs
        updating = self._updating.light and not signs
        try:
            lights = self._face.draw(
                now,
                signs,
                self.showing(Sign.EYES),
                self._mouth.loudness,
                self._shown,
                self._safety.lidar_turns,
            )
            self._link.send(
                Command(
                    hold=neck.hold,
                    rest=neck.rest,
                    signs=signs,
                    show=Show.UPDATING if updating else Show.PICTURE,
                    ack=neck.ack,
                    angle=neck.angle,
                    speed=neck.speed,
                    brow=self._face.brows,
                    lights=lights,
                )
            )
        except OSError:
            self._link = None
            self._reopen_at = now + REOPEN

    # ---- ears and eyes ----

    def _listen(self, now: float, found: Found) -> None:
        heard = self._microphones.read(self.attention.state is not State.ASLEEP)
        if heard is None:
            self.attention.sleep("microphones")
            self._mouth.hush()  # the speaker is on the same board
            found.there.add((MICROPHONES, "", "gone"))
            found.unsure |= {CHIP, RIBBON}
            return
        if heard.flat:
            found.there.add((RIBBON, "", "flat"))
        if not heard.chip:
            found.there.add((CHIP, "", "no answer"))
        if self._updating.busy:
            heard = replace(heard, name=None)  # nothing may stop it halfway
        if heard.name is not None and self._mouth.naming(heard.name):
            heard = replace(heard, name=None)  # he said it himself
        if heard.name is not None:
            self._mouth.hush()
        if heard.name is not None and not self.gate.connected:
            self._away_until = now + AWAY  # it's all that he can answer
        elif heard.name is not None and self._link:
            self._heard = heard
            if self.attention.state is State.AWAKE:  # or it's told once he is
                self.gate.tell(Woken(heard.direction, heard.score))
            self.attention.name(heard.name)
        if heard.speech:
            self.attention.speech()
        if self.attention.state is not State.ASLEEP:
            # What was kept since his name may have been sent already, if he was awake.
            for piece in heard.sound:
                if piece.taken > self._offered:
                    self._offered = piece.taken
                    his = self._mouth.during(piece.taken)
                    self.gate.offer(replace(piece, while_speaking=his))

    def _obey(self, m: Wish, now: float) -> None:
        looking = self.attention.looking
        match m:
            case Stay():
                self.attention.stay(m.seconds)
            case Sleep():
                self._wants = False
                self.attention.rest("the Mac said so")
            case Eyes():
                self._video = m.eye  # _look() closes it again if he may not
            case Look():
                self._face.show(m, now)
            case Move():
                self._neck.move(m.angle, m.speed)
            case Speak():
                self._mouth.speak(m.number, m.answers, m.named)
            case Voice():
                self._mouth.add(m.data)
            case SpeakEnd():
                self._mouth.end()
            case Hush():
                self._mouth.hush()
            case Updates():
                self._updating.hear(m)
            case Counted():
                self.battery.hear(m)
            case Allow():
                self._allowed = m.yes
            case Claude():
                self._claude, self._claude_until = m.health, now + CLAUDE
            case Drive() | Arm() | Clear():
                self._orders.append(m)
                if isinstance(m, Drive) and (m.speed or m.turn):
                    self._wants = 0 <= now - m.seen <= LASTS
            case Still():
                if not looking or self._still:
                    why = "another is being taken" if looking else "asleep"
                    self.gate.tell(NoStill(m.eye, why))
                else:
                    self._still, self._still_at = m.eye, now
                    self._still_taking = self._still_offered = False

    def between(self) -> None:
        """Between two ticks. The gate lets out 32 KB of pictures at a time, so asking
        only at each tick would hold video to 26 Mbit/s, however good the network is."""
        if self.gate.waiting:
            self.gate.flush()

    def _look(self, now: float, found: Found) -> None:
        missing = self._cameras.missing()
        found.there |= {(EYE, str(eye), "gone") for eye in missing}
        may = self.attention.looking
        if self._shut != self.attention.shut:
            self._shut = self.attention.shut
            may = False  # for this once, even if he may again since
        if not may or self._video in missing:
            self._video = None
        if self._video is None:
            self.gate.give_up(Sign.EYES)
        watching = self._video if self.showing(Sign.EYES) else None
        self._cameras.watch(watching)
        if self._still:
            self._take(self._still, now, may, missing)
        for p in self._cameras.read():
            if p.still:
                # One from an earlier request may still turn up.
                mine = self._still_taking and p.taken >= self._still_from
                if mine and p.eye is self._still and not self._still_offered:
                    self._still_offered = True
                    self.gate.offer(p)
            elif p.eye is watching:
                self.gate.offer(p)

    def _take(self, eye: Eye, now: float, may: bool, missing: set[Eye]) -> None:
        sign = _still_sign(eye)
        why = ""
        if not may:
            why = "asleep"
        elif eye in missing:
            why = "that camera has gone"
        elif now - self._still_at > STILL:
            why = "it took too long"
        elif self._still_offered:
            if not self.gate.busy(sign):
                self._still = None
        elif self._still_taking:
            if not self.showing(sign):
                why = "its light went out"
        elif self.showing(sign):
            self._still_taking, self._still_from = True, now
            self._cameras.still(eye)
        if why:
            self._still = None
            self._cameras.give_up()
            self.gate.give_up(sign)
            self.gate.tell(NoStill(eye, why))

    # ---- what the Mac is told ----

    def _tell(self) -> None:
        state, slept, signs = self._told
        connected = self.gate.connected
        if connected and not self._was_connected:
            state, signs, self._pose = State.ASLEEP, Sign(0), None
            self.battery.called()
            slept = self.attention.slept
        self._was_connected = connected
        if not connected:
            return
        now = self.attention.state
        if state is State.AWAKE and slept != self.attention.slept:
            self.gate.tell(Asleep(self.attention.why))
            state = State.ASLEEP
        if now is State.AWAKE and state is not State.AWAKE:
            self.gate.tell(Woken(self._heard.direction, self._heard.score))
            self._neck.woken()
        showing = Sign(0)
        for s in Sign:
            if self.showing(s):
                showing |= s
        if showing != signs:
            self.gate.tell(Open(int(showing)))
        self._told = now, self.attention.slept, showing

    def _tell_pose(self, now: float) -> None:
        s = self._status
        if s is None or self._link is None or not self.gate.connected:
            return
        nod, roll, turn = s.angle
        a, b, c = (j.name.lower() for j in s.joints)
        trusted = self._link.direction is not None
        angle, joints = (nod, roll, turn), (a, b, c)
        new = Pose(self._head_at, angle, joints, trusted, self._neck.moved)
        if (old := self._pose) and now < self._pose_at + POSE:
            return
        if old and replace(new, at=old.at, angle=old.angle) == old:
            by = (abs(x - y) for x, y in zip(new.angle, old.angle, strict=True))
            if max(by) < TURNED:
                return
        self._pose, self._pose_at = new, now
        self.gate.tell(new)


def _wheels(s: Pico, at: float, waits: str) -> Wheels:
    stopped = s.state is Safe.STOPPED
    needs = ""
    if stopped and Hazard.RELAY_LOCKED in s.hazards | s.causes:
        needs = "only switching him off and on clears this"
    elif stopped and s.blocking:
        needs = f"this has to go first: {', '.join(_names(s.blocking))}"
    left, right = s.odometer
    return Wheels(
        at,
        s.state.name.lower(),
        waits,
        s.stop_id if stopped else 0,
        _names(s.causes) if stopped else (),
        needs,
        _names(s.limits),
        (float(s.measured[0]), float(s.measured[1])),
        (left * MM, right * MM),
        s.boot,
        s.clearance_mm,
        s.battery_mv,
    )


def _names(flags: IntFlag) -> tuple[str, ...]:
    return tuple((f.name or "").lower().replace("_", " ") for f in flags)


def _standing(w: Wheels) -> object:
    """What the Mac hears of at once."""
    return w.state, w.waits, w.stop, w.because, w.needs


def _still_sign(eye: Eye) -> Sign:
    return Sign.STILL_LEFT if eye is Eye.LEFT else Sign.STILL_RIGHT


def run(body: Body, going: Callable[[], bool] = lambda: True) -> None:
    """The loop. It never waits for a device: threads do that."""
    deadman = Deadman(body.gate)
    deadman.start()
    try:
        while going():
            start = time.monotonic()
            body.tick()
            while (left := start + TICK - time.monotonic()) > 0:
                time.sleep(min(left, SOON) if body.gate.waiting else left)
                body.between()
    finally:
        # The lights go out soon after this. Nothing may still be on its way by then.
        body.gate.hang_up("stopping")
        deadman.stop()
