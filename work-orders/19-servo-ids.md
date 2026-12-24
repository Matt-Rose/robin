# 19 — A tool that gives each neck servo its ID

Status: done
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

Done 24 Dec 2026, by one agent on Opus 5.6, not the Sonnet that the Grade names: the owner asked for orders 17 to 19 in
one go. `head-controller/README.md`, "Numbering the servos", says how to use it.

- **It's a command in the neck test's program,** so the board needs no reflashing. `python -m robin.neck_number PORT roll`.
- **It asks all 253 IDs in turn,** at both speeds. One question to all of them would be quicker, but the maker doesn't
  say how their answers are kept apart.
- **Two new servos share a number and answer together,** so it reads the position, supply and temperature ten times.
  Two garble each other as soon as one reading differs, even if they arrive at the same angle.
- **A code review found one fault,** fixed with a test that failed first: two servos answering slightly out of step could
  pass for silence. Anything heard that isn't our own echo or a good answer now counts as garbled.
- **A power cut was tried every 5 ms** through the changes, and running it again always put things right.
- **The neck test now finds its servo at either speed,** and says "go limp" at both when the board starts.
- **For a real servo to show:** that it takes a new number within 50 ms (a guess).

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
