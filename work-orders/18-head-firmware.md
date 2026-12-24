# 18 — The head's firmware, on an emulated board

Status: done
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

Done 24 Dec 2026, by one agent on Opus 5.6. `head-controller/README.md`, "The firmware", says how to use it and what only
a real board can show.

- **In the emulator:** the Pi talks without a pause for a second while the neck and both eyebrows move. Nothing is lost,
  no servo is talked over, and new goals go out every 25 ms. A hung program is restarted after 100 ms, holds the
  head up throughout, and remembers the update.
- **Its slowest loop is 2.75 ms,** while it sends three goals. The chip's own queue holds 2.8 ms' worth, so without the
  interrupt it would only just keep up. With it, a loop held up for 6 ms loses nothing.
- **The emulator can't be an RP2350,** so the same source is built for the RP2040 there. It also sends bytes in
  no time and has no queue to overflow, so `emulator/head.mjs` adds real timing, queues and pins.
- **Update mode was already in the Pico SDK:** opening the USB port at 1200 baud. The emulator shows it works.
- **If the lights' signal ever sticks, the loop stops and the watchdog restarts the board.** Otherwise the status
  would go on saying that a sign is showing.
- The safety controller's emulator script shares `chip.mjs` with this one, and still passes.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
