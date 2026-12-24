# 16 — The head's link and lights, in simulation

Status: queued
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
- Lights are judged by the colours sent to them, not by what the board reports.
- `sabotage` has an entry for each rule, and `pixi run check` passes.

## Do not

- Move the neck or the eyebrows: order 17.
- Change how the safety controller behaves.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
