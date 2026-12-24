# 12 — Drive one neck servo through the neck test

Status: queued
Component: Head controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

From the hardware side, 24 Dec 2026. The neck joint is tested before the rest of the head is bought:

> Nods ±35°, rolls ±20° and turns ±120° without binding, 500 times, carrying 250 g.

One real servo does all three in turn. Printed blocks stand in for the other two.

## Goal

A small program that moves one XL330-M288-T back and forth between two angles a set number of times,
and records what it felt. It's the first code that talks to a neck servo, so the servo's messages
should be reusable by order 06.

## Settled

- **Never without the limits in `HARDWARE.md`, "Head":** current-based position mode, 600 mA, PWM limit
  about 360 of 885. Set them, read them back, and refuse to move if anything differs.
- Start slowly, and always from the servo's present position, never with a jump.
- **Stop and go limp** on any of: at the current limit for 1 second, more than 10° from where it should
  be for 1 second, an error from the servo, or Ctrl-C.
- After a stop it stays stopped until a person starts it again.
- Angles are at the head. For turning, the servo's angle is the head's. Nod and roll go through a rod
  and an arm: hardware will supply both curves from the 3D model, and until then the angles given are
  the servo's own.
- No hardware has been bought. Build it against a simulated servo.

## Your call

- What it runs on. Recommended: the RP2350-Zero that the head will use, commanded over USB from a Mac.
- Ease in and out of each move. Recommended: 2 seconds from end to end for nod and roll, 4 for turning.

## Escalate if

- The servo's own protocol can't confirm a limit after writing it.

## Done when

- Against the simulated servo, tests show 500 movements, and each of the stops above.
- Each run writes a file with its settings, each movement's peak current and error, and why it ended.
- `pixi run check` passes.

## Do not

- Wait for the bench tool (order 11). A person starts this program and stays with it.

## Notes

**From hardware, 24 Dec 2026.** The servo is on GP4, GP5 and GP6 of the RP2350-Zero, as in `HARDWARE.md`,
"Head controller pins". This test is also the first trial of that one-wire connection, so count and
record communication errors.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
