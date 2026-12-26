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

**From hardware, 26 Dec 2026.** Both of "Your call" are answered here, and **the two falling times in the table are corrected.** The old ones mixed two voltages: the
least was to 1.45 V and the most to 0.65 V.

- **Take the time at 0.65 V,** the voltage at which this transistor is off for certain. Start from the pulse's last edge:

| What | From | Pass |
|---|---|---|
| Falling, pulse stuck low | The last falling edge | 30 to 50 ms |
| Falling, pulse stuck high | The last rising edge | 170 to 270 ms |

  Calculated: 30 to 48 and 173 to 270, with 10% capacitors, and 40 and 225 for perfect parts. Nothing has been measured, so no limit is being loosened to suit a result. If the first
  real one misses, tell hardware before changing a number: the usual cause would be a capacitor.
- **Let the bench Pico make the pulse, with the safety Pico held in reset.** Its GP15 is then let go, and the bench Pico's GP9 can drive the line: 100 Hz, then stuck high
  or low for as long as you like. No probe, no 50 ms limit, and no change to the safety controller. It also works before any sensor is wired, when the real program
  wouldn't pulse at all.
- **GP9 may drive only while it's holding `RUN` low, and only in the `safety_board` profile.** It would otherwise close the relay with nobody deciding. Please put both in
  `bench/core/`, with a rule in `sabotage` for each. It goes back to listening before the reset is let go. The wire needs a 1k resistor in it (`HARDWARE.md`, "The bench rig").
- **Then once with the real program pulsing,** when it can run, to show that the two look the same.

## Outcome

## Verdict
