# 31 — The motor's voltage sweep

Status: queued
Component: Bench
Grade: opus
Size: S
Requires: 30, and hardware's answer to the questions below
Gate: none

## Review item

From the owner, 24 Dec 2026, through the hardware chat:

> The gist is just that I'd like you to be able to run experiments directly.

From hardware, 24 Dec 2026, in order 11's Notes:

> Build first only what the gate tests and the motor's voltage sweep need.

## Goal

One motor, alone on the bench, is run across a range of supply voltages. Split from order 11, because these aren't settled yet.

## For hardware to answer

1. **What does the sweep measure, and what is a pass?** Speed, current and braking at each voltage? From what voltage to what?
2. **Who talks to the motor?** The safety board can't be there above 14.6 V. Recommended: a USB to RS485 adapter on the Mac, or a transceiver on the
   bench Pico.
3. **What stops it?** Without the safety board there's no relay but the supply's. A motor that stops hearing commands may keep turning.
4. **Which are "the gate tests"?** Tests of the relay transistor's gate, or tests that must pass before going further?

## Settled

- The `motor` profile: 19.5 V and 3.2 A at most, somebody at the bench, and a press for each batch.
- Never with the safety board connected.

## Done when

- It runs end to end on the pretend bench, with a motor whose true figures are known.
- `check` passes.

## Notes

## Outcome

## Verdict
