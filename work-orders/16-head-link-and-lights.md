# 16 — The head's link and lights, in simulation

Status: done
Component: Head controller
Grade: opus
Size: M
Requires: none
Gate: none

## Review item

R1-15, by way of order 06, whose design the owner approved on 24 Dec 2026. `head-controller/README.md` is that
design, and the specification for this order.

## Goal

The Pi and the board understand each other, and the face works, against a simulated board. Order 13 can then
build on a head that isn't there.

## Settled

- Everything in the README's tables. If one turns out to be wrong, change the README in the same commit and
  say so.
- `core/` has no hardware code. The C++ framing is copied from the safety controller, not shared
  (`decisions.md` 12).
- **The board draws the signs** for listening, watching and taking a still, over the Pi's picture (README,
  "Signs", and `decisions.md` 16). Amended 24 Dec 2026, with the clutch taken out of the messages.
- The Python framing is the one in `safety_link.py`, used and not copied.

## Your call

- Whether `head_link.py` imports the framing from `safety_link.py`, or both import it from a new file. Moving it
  is fine if the safety controller's tests stay as they are.

## Escalate if

- A message has to change in a way that alters who does what.

## Done when

- `src/robin/head_link.py` and `test/head_sim.py` exist, and the simulator runs the real `core/`.
- Tests cover each language reading the other's messages, each controller refusing the other's, damaged and
  lost messages, the brightness limit, the board's own face, and the updating pattern with its answer, its
  30 minutes and a restart in the middle.
- **Eyes:** through random pictures, an open ring is below its minimum only for as long as a blink allows, never on
  opening, and never looks white without a still. A half-lit ring and an animated blink come out as sent.
- **Signs:** for random pictures from the Pi, no sign that's on is hidden or dimmed, none that's off is shown, and the
  total stays within the limit, with both stills at once too. A still's ring lasts at least 1 second however soon
  the Pi drops it. The status claims a sign only after the lights were sent it, and never during the board's
  own face or an update.
- `head_link.py` can say whether a sign is confirmed now, and says no once the proof is 300 ms old.
- Lights are judged by the colours sent to them, not by what the board reports.
- `sabotage` has an entry for each rule, and `pixi run check` passes.

## Do not

- Move the neck or the eyebrows: order 17.
- Change how the safety controller behaves.

## Notes

**From hardware, 25 Dec 2026.** What the lights must be able to say. Oversight has cleared these for this
repository. The Pi may draw them, or the board may: the planner's choice. (Planner, 24 Dec 2026: the board
draws the signs and the Pi the rest. It's all in the README now.)

| State | Lights |
|---|---|
| Asleep: no sound or picture leaves the Pi | Eye rings dark, mouth dark |
| Listening: sound goes to the Mac | Steady soft blue along the mouth |
| Speaking while listening | The mouth flickers warm, and its two end lights stay blue |
| Eyes open: video goes to the Mac | Both rings dim gold |
| A still goes to Claude | A white ring on the eye that took it, at least 1 second |
| Updating | One amber light sweeping along the mouth, as agreed |

- **Ears and eyes both open only once he has been woken** (owner, 25 Dec 2026).
- **The light comes first.** The Pi sends nothing until the board answers that the matching light is showing. No
  answer, nothing sent.
- **White at half brightness, not full:** eight lights then take about 240 mA, which leaves room for the rest
  within the 360 mA limit for all 24.
- **"Find the clutch" and its state in the link's messages aren't needed any more** (order 17's Notes).

## Outcome

Done 24 Dec 2026, by one agent on Opus 5.6. The numbers are in `head-controller/core/config.hpp`, `FaceCfg`.

- **The Python framing is imported from `safety_link.py`,** which hasn't changed.
- **The tests judge the colours sent to the lights:** 1,500 random pictures for the signs and the power limit, 400
  random blinks for each eye.
- **`sabotage` found five gaps in the first version of the tests,** among them eyes that opened dark. All are closed.
- **Decided here:** a `show` that the board doesn't know is refused, as a bad message is. A still's white second is
  finished whatever comes next. `last_command` in the status is the command whose picture the lights were last
  sent, so that an old answer can't confirm a new request.
- **A code review then found five faults,** each fixed with a test that failed first. The worst: a sign's confirmation ran
  out after 22 minutes, for 22 minutes. An answer is now judged by when its command was sent, which no late
  reading, old message or wrapped counter can fool.
- **For order 18:** `BoardOut::kept` has to survive a watchdog restart and not a power cut. The chip's watchdog
  scratch registers do that. `tick()` runs every millisecond.
- **For order 17:** the neck's part of the status is zero, which means limp. `disturbed`, events and
  acknowledgements aren't built.
- **For order 13:** `HeadLink(Head(), ...)` runs the Pi's own code against a head that isn't there.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
