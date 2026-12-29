# 80 — The bench reads the current that the motor reports

Status: done
Component: Bench
Grade: opus
Size: S
Requires: 79
Gate: none

## Review item

From order 79, 29 Dec 2026. Its limit rests on the current that the motors report, and nobody has seen a real one report any.

## Goal

`motor-runs` and `motor-pulls` also record the motor's own figure, beside the supply's current and what the luggage scale says. Then its scale, and how much ordinary running needs, are measured and not assumed.

## Settled

- It's in bytes 2 and 3 of the answer to a speed, a brake or a question: order 79.
- The supply's current isn't the same thing: at low speed the motor's own is much the larger of the two.

## Your call

- Whether a wrong scale fails the test. Recommended: no. Record newtons for each amp, and let a person set `push_amps`.

## Escalate if

- The bench Pico's message has no room.

## Done when

- `--pretend` gives both figures, a test fails if they're wrong, and `check`, `sabotage` and `emulate-bench` pass.
- `bench/README.md` says how to set `push_amps` from them.

## Do not

- Loosen any limit of the bench.

## Notes

## Outcome

Done in simulation, 29 Dec 2026. `motor-runs` and `motor-pulls` record `own_amps` beside the supply's current. It never fails a test: a person works out newtons for each amp from the scale's kg, and `bench/README.md`, "A motor alone", says how to set `push_amps` from that. The bench Pico's messages are version 4, so it needs its new firmware.

## Verdict
