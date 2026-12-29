"""His battery: what he says about it unasked, and what he's told when somebody talks
with him.

    battery = HisBattery("robin", store, now)
    battery.hear(Battery(Step.ASK, 0.2, charging=False))
    battery.due                 # the step that he should speak of now, or None
    battery.told(...)           # for Claude, and for the check, in each turn

This says what's left to say. When he may say it is mind.py's: never over somebody, or
over trouble, or at night. Each body has a battery of its own, and he speaks of it only
where that body is. The words, a line for each step, are in agent/prompts/unasked.toml.
Design: agent/README.md, "His battery".
"""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta

from robin.agent.store import Store
from robin.between import Battery, Step

OLD = timedelta(minutes=3)  # a body says so every minute. After this nobody knows
JUST = timedelta(minutes=1)  # whoever speaks this soon after a line has heard it. Guess
LATELY = timedelta(minutes=10)  # and until then he's told that he said it. Guess
AGAIN = timedelta(minutes=10)  # before he asks again, if the plug was only loose
STEPS = tuple(Step)

# What each step means for him, as Claude and the check are told.
MEANS = {
    Step.FINE: "fine: you need nothing",
    Step.ASK: "getting low: you'd like to be charged soon",
    Step.PARKED: "nearly empty: you can't drive until you've been charged",
    Step.SLEEP: "empty: you're about to switch yourself off",
}
NOT_KNOWN = "not known just now"
SAY_SO = "whoever is there may not have heard that yet, so tell them in this answer"
# Did he? Only words that can hardly be about anything else count. If he said it some
# other way, or in another language, they hear it once more. If "whisk the batter" or
# "who's in charge" counted, they'd never hear it at all.
_SPOKE_OF_IT = re.compile(
    r"\b(battery|batteries|charger|recharg(e|ed|ing)|charg(e|ing) me|plug(ging)? me in"
    r"|needs? (charging|a charge|to be charged))\b",
    re.IGNORECASE,
)


def further(a: Step, b: Step) -> bool:
    return STEPS.index(a) > STEPS.index(b)


type Aside = tuple[datetime, str] | None  # what he said unasked, and when


class HisBattery:
    def __init__(self, body: str, store: Store, now: Callable[[], datetime]) -> None:
        self.body, self._store, self._now = body, store, now
        self._is: Battery | None = None
        self._at = now()  # when that was
        # The furthest step that anybody has heard of since it was last fine. The record
        # has it too, so a new start of the program doesn't make him say it twice.
        self._spoken = store.spoken_of(body)
        self._when: dict[
            Step, datetime
        ] = {}  # he last spoke of each, fine since or not
        self._here = Step.FINE  # the furthest, and
        self._when_here: dict[Step, datetime] = {}  # when, in this conversation
        self._line: Aside = None  # what he last said unasked
        self._waits = False  # for that body's next word of it
        self._to_say: Step | None = None  # what Claude was asked to speak of

    def hear(self, battery: Battery) -> None:
        self._is, self._at, self._waits = battery, self._now(), False
        if battery.step is Step.FINE:
            self._here, self._to_say = Step.FINE, None
            self._goes_back_to(Step.FINE)
        elif battery.step is not Step.SLEEP or battery.charging:
            # It isn't switching itself off any more. If it ever does, that's another
            # goodbye. It may not be fine in between: it still owes a charge.
            self._goes_back_to(Step.PARKED)

    def _goes_back_to(self, step: Step) -> None:
        if further(self._spoken, step):
            self._heard_of(step)

    def _heard_of(self, step: Step) -> None:
        self._store.spoke_of(self.body, step)
        self._spoken = step

    @property
    def _needs(self) -> Step:
        """What he'd speak of, if nobody had heard. FINE is nothing, and so it is while
        the charger is in, because somebody has seen to it. Nor by an old reading: they
        may have since."""
        b = self._is
        if b is None or b.charging or self._now() - self._at > OLD:
            return Step.FINE
        return b.step

    @property
    def due(self) -> Step | None:
        """What nobody has heard yet. One that goes back is no news. Nor is one that
        comes back at once, though it was fine in between: the plug may be loose."""
        step = self._needs
        if self._waits or not further(step, self._spoken):
            return None
        return None if self._just_said(step, self._when) else step

    @property
    def leaving(self) -> bool:
        """He has said goodbye, and that body is switching itself off."""
        return self._needs is self._spoken is Step.SLEEP

    def _just_said(self, step: Step, when: Mapping[Step, datetime]) -> bool:
        """That one, or a further one? Goodbye is always news."""
        now, those = self._now(), [at for x, at in when.items() if not further(step, x)]
        return step is not Step.SLEEP and any(now - at < AGAIN for at in those)

    def says(self, conversation: int | None, step: Step, words: str) -> None:
        """He's about to, unasked. It's written down first, like all that he says."""
        now = self._now()
        self._store.unasked(now, conversation, self.body, step, words)
        self._spoken = self._here = step
        self._when[step] = self._when_here[step] = now
        self._line = now, words

    def not_heard(self, step: Step) -> None:
        """Nobody did, of what he said unasked: his voice was unwell, or that body had
        gone. So he says it again, but not before that body next says how it is, and
        not soon either, unless it's goodbye."""
        if self._spoken is step:
            self._waits = True
            before = STEPS[STEPS.index(step) - 1]
            self._spoken = before
            self._store.spoke_of(self.body, before)
        # Nor may Claude think that they know. Only _when stays, or he'd try each minute
        # for as long as his voice is unwell.
        self._line = None
        if self._here is step:
            self._here = STEPS[STEPS.index(step) - 1]
        self._when_here.pop(step, None)

    # ---- with somebody ----

    def begins(self) -> None:
        """A conversation does, so whoever it is may not have heard."""
        just = self._line is not None and self._now() - self._line[0] <= JUST
        self._here = self._spoken if just else Step.FINE
        self._when_here = {**self._when} if just else {}

    def told(self, may_say_so: bool) -> Mapping[str, str]:
        """How it is, for the next answer. Nothing, if that body has never said: it runs
        from the mains then, or he's typed to. `may_say_so`: is this a moment for him to
        bring it up himself?"""
        b, self._to_say = self._is, None
        if b is None:
            return {}
        now = self._now()
        said: dict[str, str] = {}
        if self._line is not None and now - self._line[0] <= LATELY:
            said["you_said"] = self._line[1]
        self._line = None  # once is enough
        if now - self._at > OLD:
            return {"how_it_is": NOT_KNOWN, **said}
        step = self._needs
        news = further(step, self._here) and not self._just_said(step, self._when_here)
        if may_say_so and news:
            self._to_say, said["say_so"] = step, SAY_SO
        return {
            "how_it_is": MEANS[b.step],
            "left": _left(b.left),
            "charger": "plugged in" if b.charging else "not plugged in",
            **said,
        }

    @property
    def untold(self) -> Aside:
        """What he said unasked, until Claude has been told that he did."""
        return self._line

    def not_told(self, line: Aside) -> None:
        """It was for an answer that nobody will hear, because they went on. So it's
        still to be told, unless he has said something since."""
        self._line = self._line or line

    def answered(self, said: Sequence[str]) -> None:
        """They've heard this of his answer, however it ended. If he spoke of it when he
        was asked to, that was his once at this step."""
        step, self._to_say = self._to_say, None
        if step is None or not any(map(_SPOKE_OF_IT.search, said)):
            return
        self._when[step] = self._when_here[step] = self._now()
        if further(step, self._here):
            self._here = step
        if further(step, self._spoken):
            self._heard_of(step)


def _left(share: float | None) -> str:
    """It's only counted, so it's given no more exactly than that's worth."""
    if share is None:
        return NOT_KNOWN
    near = round(share * 20) * 5
    return f"about {near} percent" if near else "less than 5 percent"
