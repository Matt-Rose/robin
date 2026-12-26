# 29 — One list of what's wrong with him

Status: done
Component: Pi's side
Grade: opus
Size: M
Requires: 28
Gate: none

## Review item

The owner, 25 Dec 2026:

> Is there a way for suspected hardware faults to be reported up the stack so he can tell me about them verbally? (Makes me think of
> Marvin complaining about the diodes down his left side.)

## Goal

The Pi gathers every fault and suspicion into one list and keeps the Mac told, so that he can say what's wrong with him and be right about it.
Order 14 gives him the words.

## Settled

- **It builds on `trouble`,** which already carries the head, the neck, the microphones and the eyes to the Mac.
- **Each entry has:** the part and its side, what was seen, whether it's *broken* or only *suspected*, when it began, how often it has
  happened, and what he can't do because of it.
- **The safety controller joins the list.** The Pi reads its status. In stage 1a that's all it does: it sends nothing that arms or moves him.
- **A person's doing isn't a fault:** the stop button, the charger, a bump, a drop, or someone turning his head.
- **It's kept through a restart of the Pi,** or a fault that comes and goes would never add up to a suspicion. The card is read-only
  (order 25), so either the Mac keeps the history or there's a small place that can be written.
- **The lights on his back don't depend on any of this.** His voice comes from the Mac, so without the Mac he can't speak of a fault.

## Your call

- What makes a suspicion. Recommended to start: a part that has failed and come back three times in a day; a relay release drifting
  towards either limit; a sensor that misses many more readings than its twin on the other side.
- Where the history lives. Recommended: the Mac.

## Escalate if

- It would need a message that lets the Mac clear a stop. It mustn't.

## Done when

- Each fault that the simulators can make ends up in the list under the right name and side, and leaves it when it's mended.
- One bad reading makes no entry. Neither does anything on the list of people's doings.
- `check` and `body-sabotage` pass.

## Do not

- Decide what he says, or how he feels about it. That's order 14 and the private repository.

## Notes

**From coding (controllers), 26 Dec 2026,** after order 28. It's all in `safety_link.py`:

- `status.faults` names the part and side. Together with `causes`, `release_ms` and `bad_releases`, that's what the safety controller knows.
- `link.missed[Part...]` counts missed readings since the Pi began to listen. It's for comparing twins: `Part` lists them in pairs.
- **Several at once usually have one cause:** all eight drop sensors, or both motors, means a shared wire or supply. Say that, not eight faults.
- **It counts from when the Pi's program starts,** so whatever keeps the history has to add the runs together.

## Outcome

Done, 26 Dec 2026, in simulation. `src/robin/body/symptoms.py` on the Pi, and `faults.py` on the Mac. How it works and what counts as suspected: `body/README.md`, "What's wrong with him". Why: `decisions.md` 30.

- **Every fault that the head's and the safety controller's simulators can make** gets onto the list under its own name and side, and off it again. Both run the boards' real decisions, and his real program listens.
- **All three recommended suspicions are in.** The relay's is compared with its own first releases, not with the controller's limits.
- **The history is on the Mac,** as recommended.
- **Nothing had to be escalated.** He never writes to the safety controller at all.
- **A trap in the count of missed readings:** a sensor that has never worked since power-on misses none, so its count can't show that it's still silent.
- **The messages are version 5.** `trouble` now carries the whole list, where it used to carry each change.
- **The review found 10 faults,** all of them real. Most were about restarts and gaps: a fault behind a quiet board looked mended for a moment, days without the Mac looked like one bad day, and only the first of many
  crashes counted. A relay that always took equally long was never seen to have got slower. Nine are fixed here. The tenth, two programs on one port, is half in `safety_link.py`, and is asked for in the controllers' inbox.
  A second review, of the fixes, found 5 more, fixed too: the worst would have had him grip and drop his head every 2 minutes with a weak servo.
- **For the agent:** `Faults.hear`, `wrong` and `mended`.
- **For the bench:** how many readings a healthy sensor misses, which decides whether 1,000 a day is a sensible limit.

## Verdict
