"""Joins the parts: one loop, every 10 ms, that makes every decision. `Body.tick` is the
list of what happens in each round, in order, and the order matters.

The devices are handed in, so that the simulator can use the same program. start.py has
the real ones.
"""

import math
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import replace

from robin.body.attention import Attention, State
from robin.body.battery import Battery
from robin.body.board import Board
from robin.body.devices import Cameras, Heard, Microphones
from robin.body.face import Face, Trouble as Shown
from robin.body.gate import Deadman, Dial, Gate
from robin.body.goodbye import Goodbye, NoPower, Power
from robin.body.health import Judge, Reading
from robin.body.leave import Leave
from robin.body.looking import Looking
from robin.body.neck import Neck
from robin.body.reins import Reins
from robin.body.reports import PoseReports, WheelReports
from robin.body.symptoms import (
    BEHIND_HEAD,
    CHIP,
    HEAD,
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
    Allow,
    Arm,
    Asleep,
    Claude,
    Clear,
    Counted,
    Drive,
    Eyes,
    Gyro,
    Hush,
    Look,
    Move,
    Open,
    Rest,
    Sleep,
    Speak,
    SpeakEnd,
    Stay,
    Step,
    Still,
    Updates,
    Voice,
    Wish,
    Woken,
)
from robin.head_link import Command, HeadLink, Joint, Show, Sign
from robin.safety_link import Battery as Level

TICK = 0.01  # s
SOON = 0.002  # s, while a picture waits. See between()
AWAY = 10.0  # s to show that he can't reach the Mac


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
        self.attention = Attention(clock)
        self._board = Board(open_head, clock)
        self.gate = Gate(name, program, self.attention, self.showing, dial, clock)
        # what he hears and says
        self._microphones = microphones
        self._offered = 0.0  # when the last sound given to the gate was taken
        self._named = Heard()  # the last time that somebody said his name
        self._mouth = Mouth(speaker, clock)
        self._lines = lines or {}
        # what he sees, and how he looks
        self._looking = Looking(cameras, self.attention, self.gate, self.showing, clock)
        self._face = Face(random.Random(seed))
        self._neck = Neck(clock)
        self._away_until = -math.inf  # until then he shows that he can't reach the Mac
        self._shown: Shown | None = None  # what he shows without being asked
        # how he is
        self._safety = Safety(open_safety, clock)
        self._symptoms = Symptoms(clock, starting)
        self._health, self._judge = health, Judge(clock)
        self.battery = Battery(clock, battery_out, open_safety is not None)
        self._goodbye = Goodbye(power or NoPower(), clock)
        self._updating = Updating(job or NoJob(), clock)
        # whether he may drive
        self._leave = Leave(
            self._safety,
            self.battery,
            self._updating,
            self.attention,
            self.showing,
            online,
            clock,
        )
        # what the Mac has been told
        self._told = State.ASLEEP, 0, Sign(0)
        self._was_connected = False
        self._wheels, self._pose = WheelReports(clock), PoseReports(clock)

    def showing(self, signs: Sign) -> bool:
        """Can people see all of these lights, at this moment?"""
        return self._board.showing(signs)

    def tick(self) -> None:
        now, found = self._clock(), Found()
        self._board.listen()
        for m in self.gate.receive():
            self._obey(m, now)
        if not self.gate.calling:
            self._mouth.alone()
        self._mouth.tick()
        self._listen(now, found)
        self._miss_the_mac(now)
        self._look_at_the_head(found)
        self._safety.look(found)
        self._watch_the_battery()
        self._look_at_the_pi(found)
        self.attention.tick(self.showing(Sign.EARS))
        self._leave.go_out(self._board.answers and self.gate.connected)
        self._update()
        self._looking.tick(found)
        self._leave.tick(self.gate.connected)
        self._shown = self._trouble_to_show(now, found)
        self._symptoms.tick(found, self.gate.connected)
        self._tell()
        self.gate.flush()
        self._command(now)

    def between(self) -> None:
        """Between two ticks. The gate lets out 32 KB of pictures at a time, so asking
        only at each tick would hold video to 26 Mbit/s, however good the network is."""
        if self.gate.waiting:
            self.gate.flush()

    # ---- what the Mac wants ----

    def _obey(self, m: Wish, now: float) -> None:
        match m:
            case Stay():
                self.attention.stay(m.seconds)
            case Sleep():
                self._good_night()
            case Rest():
                self._good_night()
                self._neck.turned_off()
            case Eyes():
                self._looking.video = m.eye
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
                self._leave.allowed = m.yes
            case Claude():
                self._leave.claude(m.health)
            case Drive() | Arm() | Clear():
                self._leave.order(m)
            case Still():
                self._looking.still(m.eye)

    def _good_night(self) -> None:
        self._leave.good_night()
        self.attention.rest("the Mac said so")

    # ---- what he hears ----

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
        elif heard.name is not None and self._board.here:
            self._named = heard
            if self.attention.state is State.AWAKE:  # or it's told once he is
                self.gate.tell(Woken(heard.direction, heard.score))
            self.attention.name(heard.name)
            self._neck.called()
        if heard.speech:
            self.attention.speech()
        if self.attention.state is not State.ASLEEP:
            # What was kept since his name may have been sent already, if he was awake.
            for piece in heard.sound:
                if piece.taken > self._offered:
                    self._offered = piece.taken
                    his = self._mouth.during(piece.taken)
                    self.gate.offer(replace(piece, while_speaking=his))

    # ---- who's there, and how he is ----

    def _miss_the_mac(self, now: float) -> None:
        """Without it he can only sleep. If it goes while he's up, he shows that."""
        if self.gate.connected:
            self._away_until = -math.inf
            return
        if self.attention.state is not State.ASLEEP or self.attention.out:
            self._away_until = now + AWAY
        self.attention.rest("the Mac has gone")

    def _look_at_the_head(self, found: Found) -> None:
        if not self._board.here:
            self.attention.rest("head")
        if not self._board.answers:
            found.there.add((HEAD, "", "no answer"))
            found.unsure |= BEHIND_HEAD
        elif self._board.status:
            look_at_neck(self._board.status, found)

    def _watch_the_battery(self) -> None:
        was = self.battery.low
        self.battery.tick(self._safety.status)
        if self.battery.low and not (was or self.battery.leaving):
            if not self.gate.connected and not self.battery.charging:
                self._mouth.say(self._lines.get(Step.PARKED, b""))
        head = self._board.status
        self._goodbye.tick(
            self.battery.leaving,
            self.gate.connected,
            self._mouth.busy,
            self._mouth.said,
            all(j is Joint.LIMP for j in head.joints) if head else True,
            self._updating.busy,
            lambda: self._mouth.say(self._lines.get(Step.SLEEP, b"")),
        )
        if self._goodbye.over:
            self.attention.rest("battery")

    def _look_at_the_pi(self, found: Found) -> None:
        if self._health is None:
            return
        r, s = self._health(), self._safety.status
        self.gate.signal = r.signal
        flat = s is not None and s.battery in (Level.LOW, Level.EMPTY)
        self._judge.look(r, self.gate.trip, flat or self.battery.low, found)

    def _update(self) -> None:
        """Only while nobody needs him."""
        self._updating.tick(
            self.attention.state is State.ASLEEP
            and not self.attention.out
            and not self.gate.holding
            and self.battery.may_update,
            self.gate.connected,
            self._board.shows == Show.UPDATING,
            self._board.updating,
        )

    # ---- what people see ----

    def _trouble_to_show(self, now: float, found: Found) -> Shown | None:
        if found.there & {(MICROPHONES, "", "gone"), (RIBBON, "", "flat")}:
            return Shown.DEAF
        return Shown.AWAY if now < self._away_until else None

    def _signs(self) -> Sign:
        """What's still on its way needs its light too."""
        ears = self.attention.state is not State.ASLEEP
        signs = self.gate.holding | self._looking.signs
        return signs | Sign.EARS if ears else signs

    def _command(self, now: float) -> None:
        signs = self._signs()
        neck = self._neck.tick(
            self._board.lately,
            self.attention.looking,
            self.gate.connected,
            self._goodbye.over,
            self._mouth.busy,
        )
        if not self._board.due(signs):
            return
        lights = self._face.draw(
            now,
            signs,
            self.showing(Sign.EYES),
            self._mouth.loudness,
            self._shown,
            self._safety.lidar_turns,
        )
        updating = self._updating.light and not signs
        self._board.tell(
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

    # ---- what the Mac is told ----

    def _tell(self) -> None:
        connected = self.gate.connected
        if connected and not self._was_connected:
            self._told = State.ASLEEP, self.attention.slept, Sign(0)
            self._pose.afresh()
            self.battery.called()
        self._was_connected = connected
        if not connected:
            self._wheels.afresh()
            return
        self._tell_whether_hes_awake()
        for news in (
            self._pose.news(self._board, self._neck.moved),
            self._wheels.news(self._safety, self._leave.waits),
            *self._mouth.news(),
            self._updating.news(),
            self._symptoms.news(self._safety),
            self.battery.news(),
        ):
            if news:
                self.gate.tell(news)
        for reading in self._safety.around:
            # Closing his eyes waits for what's on its way, so nothing may follow
            awake = self.attention.state is State.AWAKE
            if self._looking.video or awake and isinstance(reading, Gyro):
                self.gate.sense(reading)

    def _tell_whether_hes_awake(self) -> None:
        state, slept, signs = self._told
        now = self.attention.state
        if state is State.AWAKE and slept != self.attention.slept:
            self.gate.tell(Asleep(self.attention.why))
            state = State.ASLEEP
        if now is State.AWAKE and state is not State.AWAKE:
            self.gate.tell(Woken(self._named.direction, self._named.score))
            self._neck.woken()
        showing = Sign(0)
        for s in Sign:
            if self.showing(s):
                showing |= s
        if showing != signs:
            self.gate.tell(Open(int(showing)))
        self._told = now, self.attention.slept, showing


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
