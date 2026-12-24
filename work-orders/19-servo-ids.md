# 19 — A tool that gives each neck servo its ID

Status: queued
Component: Head controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

R1-15, by way of order 06, whose design the owner approved on 24 Dec 2026. `head-controller/README.md` is that
design, and the specification for this order.

## Goal

Three servos that all leave the factory as number 1 can share one wire.

## Settled

- IDs are 1 nod, 2 roll, 3 turn, at 115,200 baud (`head-controller/README.md`, "Inside the board").
- One servo at a time, on the neck test's board and wiring.
- The servo stays limp throughout. Its ID and speed can only be written while it is (maker).
- The neck test must still run afterwards, on a servo with any ID and either speed.

## Your call

- Whether it's part of the neck test's program or its own. Recommended: a command in the same one, so the board
  needs no reflashing.

## Escalate if

- The neck test has shown the wire to be unreliable: then the speed stays at 57,600.

## Done when

- Against the imaginary servo it finds one at either speed, sets it, finds it again and says so. It refuses if
  more than one answers.
- Running it twice does no harm, and a power cut halfway can be recovered by running it again.
- `pixi run check` and `sabotage` pass, and the README says how to use it.

## Do not

- Move the servo.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
