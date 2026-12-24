# 10 — The stop button's contact is now normally closed

Status: queued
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

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
