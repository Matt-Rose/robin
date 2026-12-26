# 28 — Say which part is at fault

Status: done
Component: Safety controller
Grade: opus
Size: S
Requires: none
Gate: none

## Review item

The owner, 25 Dec 2026:

> Is there a way for suspected hardware faults to be reported up the stack so he can tell me about them verbally? (Makes me think of
> Marvin complaining about the diodes down his left side.)

## Goal

The safety controller's status names the part, and its side, so that order 29 can pass it on. Today it says that "a motor" or "a drop
sensor" is silent, but not which. It reports only. Nothing about when he stops changes.

## Settled

- **Which one:** each motor's silence and error, each drop sensor's, each depth sensor's, and the battery sensor's. Bumps, drops and the
  motors' error bytes already have a side.
- **Suspicions, not only faults:** the status already has how long the relay last took to let go, and how many bad releases in a row.
  Add how often each sensor and motor has missed a reading since power-on, so that a bad joint shows before it fails.
- **The message's version goes up,** in the Pico and in `safety_link.py` together.

## Your call

- Bits or small counters. Recommended: a bit for each part that's silent now, and one saturating count for each part.

## Escalate if

- The status no longer fits its packet (`kMaxPayload`).

## Done when

- For each sensor and motor, a test makes that one fail and sees only its name.
- One missed reading in ten shows in the counts, without a stop.
- `check`, `sabotage`, `emulate` and the firmware build pass.

## Do not

- Change any timeout, threshold or stop.

## Notes

## Outcome

Done by one agent on Opus 5.6, 26 Dec 2026, in simulation only. How it works is in `safety-controller/README.md`, "Which part is at fault".

- **Every sensor and motor is named by itself,** in the tests that make each one fail. The name stays until the stop is acknowledged.
- **The counts wrap at 256, instead of stopping at the most they can hold** as recommended. The Pi adds up the changes, so it can still compare a sensor with its twin
  after days.
- **The message is version 4,** 91 of the 96 bytes that fit. One is a random number for each start, so the Pi knows when the counts have begun again. Another field of any size needs a longer packet.
- **One trap:** the Pico can't read the other sensors while it restarts one, so a dead depth sensor would have had all eight drop sensors blamed. They no
  longer are. That part of the firmware has only been compiled.
- **The code review found four faults, all fixed.** The worst: if both motors went silent together, only the first was named, which would have hidden a shared wire.
- **The simulated Pico now restarts as a real one does,** with its clock and readings at nothing.

## Verdict
