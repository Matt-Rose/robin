# 51 — Stop driving before the battery is flat

Status: queued
Component: Pi's side
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

The owner, 28 Dec 2026, about the low-battery cut-off:

> Can we disable the motors at a slightly higher level so he can still say that he needs charging before fully switching off?

`HARDWARE.md` has given these levels since 24 Dec, but nothing acts on them: the safety controller only lights a lamp and passes the reading on.

## Goal

His battery runs down in steps, so that he can still ask for a charge long after he has stopped driving. Stage 1b: it runs when driving joins the Pi's side, and
matters only once he has a battery. Order 52 gives him the words.

## Settled

| Step | When | What he does |
|---|---|---|
| Ask | about 25% left, by counting charge | Carries on, and asks to be charged |
| Stop driving | under 12.5 V, or about 10% left | Stops, disarms, and won't drive again until he's charged. Still sees, hears and talks |
| Sleep | under 12.0 V | Says goodbye, and the Pi shuts down cleanly |
| Cut-off | about 11.5 V | A circuit of its own removes the power, whatever the software is doing |

- **The Pi decides, not the safety controller** (`decisions.md` 6): a failed battery reading mustn't strand him. If the reading is missing he carries on, and the fault list says so.
- **Disarm, don't just send a speed of zero.** That opens the motors' relay, whose coil alone takes well over a watt.
- **Once stopped, he stays stopped until the charger has been in.** The voltage rises when the motors stop, so without that he'd start and stop over and over.
- **Use the safety controller's own levels,** `Battery.LOW` and `Battery.EMPTY` in its status. They're smoothed over about 5 s, so a motor starting doesn't trip them. The
  voltages stay in `config.hpp`, once.
- **Both ways of judging are needed.** This battery's voltage hardly moves until it's nearly flat, so counting charge gives the early warning. The voltage is the one to trust at the end.
- **The count is the Mac's to keep,** because nothing is written to the Pi's card. The current is in the same status. A charge with his switch off isn't seen, so after
  that the count is unknown until he has been seen to fill up, and only the voltage counts.

## Your call

- The two percentages. They're guesses: 10% of the battery is roughly an hour of listening (calculated). Set them after watching one battery run down.
- How long to wait between his goodbye and the shutdown. Recommended: until he has finished speaking, 20 s at most.

## Escalate if

- A clean shutdown can take longer than the battery needs to fall from 12.0 to 11.9 V. The cut-off's parts let it open as high as 11.9 V until it has been trimmed on the bench.

## Done when

- With the simulated safety controller, a battery running down goes through the steps in order, and each step happens once.
- Tests: the voltage springing back doesn't let him drive; a missing reading doesn't stop him; plugging in the charger at any step lets him start again; an unknown count leaves
  the voltage steps working.

## Do not

- Change what the safety controller does with its battery reading.

## Notes

## Outcome

## Verdict
