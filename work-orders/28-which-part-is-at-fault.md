# 28 — Say which part is at fault

Status: queued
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

## Verdict
