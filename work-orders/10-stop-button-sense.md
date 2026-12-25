# 10 — The stop button's contact is now normally closed

Status: done
Component: Safety controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

From the hardware chat, 24 Dec 2026, with its answer to R1-1:

> The stop button's second contact is now normally closed to ground, so high means pressed or a broken
> wire.

## Goal

A broken stop button wire stops the robot instead of hiding the button, as the bumpers already do.

## Settled

- GP12 high = pressed or broken. Low = released. The internal pull-up stays.
- The button's other contact still cuts the relay's coil by itself, without the Pico.

## Your call

- Nothing.

## Escalate if

- Anything relies on GP12 being low when pressed other than `board.hpp`, `main.cpp`, the emulator and
  the docs.

## Done when

- The firmware, the emulator's inputs, `board.hpp`'s comment and the README agree on the new sense.
- An emulator run shows that a disconnected GP12 keeps the robot stopped.
- `pixi run check` and `pixi run emulate` pass.

## Do not

- Change GP13. The charger is still low when plugged in.

## Notes

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6. High on GP12 now means pressed or a broken wire, in the firmware, `board.hpp`, the emulator and the README.

The emulator runs two new cases on the real main loop: with GP12 never connected he doesn't arm, and if the wire breaks while he's
driving he stops within a tick. An unconnected pin follows the firmware's own pull-up there, so both fail if that's taken out. All of it is
emulated: nothing is wired yet.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
