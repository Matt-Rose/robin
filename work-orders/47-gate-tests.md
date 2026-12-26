# 47 — Test the relay transistor's gate

Status: queued
Component: Bench
Grade: opus
Size: S
Requires: 30
Gate: none

## Review item

From hardware, 26 Dec 2026:

> **The gate tests** need no motor. If `relay-open` doesn't cover them, please add them: the figures are in order 31's Notes, answer 4.

`relay-open` doesn't. It times the relay from the motors' supply on channel 0, and never reads the gate on channel 2.

## Goal

A bench test, `gate`, that reads the gate of the relay's transistor and judges it against hardware's figures.

## Settled

From order 31's Notes, answer 4. The `safety_board` profile, with no motor. A 91 ohm 5 W resistor can stand in for the relay's coil.

| What | Pass |
|---|---|
| While pulsing, charger's wire clear | 2.8 to 4.6 V |
| Charger's wire grounded | 0.65 V at most |
| Falling, pulse stuck low | 13 to 42 ms |
| Falling, pulse stuck high | 104 to 269 ms |

## Your call

- Where in its fall the time is taken. Ask hardware if the figures don't say: it changes the answer.
- How the pulse is made to stick high or low. The debug probe can halt the safety Pico in either state, for the 50 ms before its watchdog restarts it. That's too
  short to see a fall from high.

## Escalate if

- It needs a change to the safety controller's own firmware.

## Done when

- On the pretend bench it passes a healthy gate, and fails one that's outside each of the four limits.
- `check` passes, and `sabotage` catches each limit being ignored.

## Do not

- Loosen a limit to get it to run.

## Notes

## Outcome

## Verdict
