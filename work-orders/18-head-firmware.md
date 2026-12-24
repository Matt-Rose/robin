# 18 — The head's firmware, on an emulated board

Status: queued
Component: Head controller
Grade: opus
Size: M
Requires: 17
Gate: none

## Review item

R1-15, by way of order 06, whose design the owner approved on 24 Dec 2026. `head-controller/README.md` is that
design, and the specification for this order.

## Goal

The real main loop runs, with both serial ports and the lights busy at once, before there is a board.

## Settled

- Everything in the README's tables. If one turns out to be wrong, change the README in the same commit and
  say so.
- Pins are in `HARDWARE.md`, "Head controller pins".
- Only byte moving happens in interrupts or DMA. Every decision stays in the main loop.

## Your call

- Whether to share the safety controller's emulator script. It may move, but must still pass.

## Escalate if

- The emulator can't stand in for something this needs, such as the lights' PIO.

## Done when

- `pixi run` has a task that builds the firmware, and one that runs it in the emulator.
- In the emulator, both serial ports run at full rate together and nothing is lost, the watchdog restarts a
  stuck loop, and a wrong pin or a blocked port makes a check fail.
- The README says what only a real board can show.
- `pixi run check` passes.

## Do not

- Bring in the neck test's program: it stays a separate one.

## Notes

- **From the planner, 24 Dec 2026: the firmware goes into its update mode on request over USB,** because BOOT is hard to
  reach (`HARDWARE.md`, "Head controller pins"). BOOT is for when that fails. Not on a request from the Pi's link:
  new head firmware needs a person (`decisions.md` 12).
- Order 16's Outcome says what the firmware has to keep across a watchdog restart.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
