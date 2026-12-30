"""His cameras: which may run, and what becomes of their pictures. Each runs only while
people can see its light, and closes when he may no longer look. The gate asks about
every picture again. Design: body/README.md, "Seeing".
"""

from collections.abc import Callable

from robin.body.attention import Attention
from robin.body.devices import Cameras
from robin.body.gate import Gate, light_of
from robin.body.symptoms import EYE, Found
from robin.body.wire import Eye, NoStill
from robin.head_link import Sign

LONGEST = 10.0  # s from asking for a still to giving up


class Looking:
    def __init__(
        self,
        cameras: Cameras,
        attention: Attention,
        gate: Gate,
        showing: Callable[[Sign], bool],
        clock: Callable[[], float],
    ) -> None:
        self._cameras, self._attention, self._gate = cameras, attention, gate
        self._showing, self._clock = showing, clock
        self.video: Eye | None = None  # the Mac wants this one. tick() closes it again
        self._shut = 0  # as Attention counts it
        self._still: Eye | None = None
        self._asked = self._began = 0.0  # when the Mac asked, and the camera started
        self._taking = self._offered = False

    @property
    def signs(self) -> Sign:
        """The lights that this needs."""
        signs = Sign.EYES if self.video else Sign(0)
        return signs | light_of(self._still, still=True) if self._still else signs

    def still(self, eye: Eye) -> None:
        looking = self._attention.looking
        if not looking or self._still:
            why = "another is being taken" if looking else "asleep"
            self._gate.tell(NoStill(eye, why))
            return
        self._still, self._asked = eye, self._clock()
        self._taking = self._offered = False

    def tick(self, found: Found) -> None:
        missing = self._cameras.missing()
        found.there |= {(EYE, str(eye), "gone") for eye in missing}
        may = self._attention.looking
        if self._shut != self._attention.shut:
            self._shut = self._attention.shut
            may = False  # for this once, even if he may again since
        if not may or self.video in missing:
            self.video = None
        if self.video is None:
            self._gate.give_up(Sign.EYES)
        watching = self.video if self._showing(Sign.EYES) else None
        self._cameras.watch(watching)
        if self._still:
            self._take(self._still, may, missing)
        for p in self._cameras.read():
            if p.still:
                # One from an earlier request may still turn up.
                mine = self._taking and p.taken >= self._began
                if mine and p.eye is self._still and not self._offered:
                    self._offered = True
                    self._gate.offer(p)
            elif p.eye is watching:
                self._gate.offer(p)

    def _take(self, eye: Eye, may: bool, missing: set[Eye]) -> None:
        """A still's next step: its light, its picture, and then the way to the Mac."""
        now, sign = self._clock(), light_of(eye, still=True)
        why = ""
        if not may:
            why = "asleep"
        elif eye in missing:
            why = "that camera has gone"
        elif now - self._asked > LONGEST:
            why = "it took too long"
        elif self._offered:
            if not self._gate.busy(sign):
                self._still = None
        elif self._taking:
            if not self._showing(sign):
                why = "its light went out"
        elif self._showing(sign):
            self._taking, self._began = True, now
            self._cameras.still(eye)
        if why:
            self._still = None
            self._cameras.give_up()
            self._gate.give_up(sign)
            self._gate.tell(NoStill(eye, why))
