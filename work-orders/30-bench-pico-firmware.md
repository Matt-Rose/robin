# 30 — The bench Pico's firmware

Status: queued
Component: Bench
Grade: opus
Size: M
Requires: 11
Gate: none

## Review item

From the owner, 24 Dec 2026, through the hardware chat:

> The gist is just that I'd like you to be able to run experiments directly.

## Goal

The bench Pico runs `bench/core/` on a real board, so that the bench tool works with real hardware. Split from order 11.

## Settled

- **`bench/core/` decides.** The firmware reads pins, sets pins and moves bytes. The wiring is in `bench/README.md`, and the messages in `core/bench.hpp`.
- **The supply's relay and every output are off** at power-on, in reset, after a crash and while a halted Pico's pins are let go. A watchdog resets it.
- **Three channels at 10,000 readings a second each,** and edges on one clock with them, good to 10 microseconds. A reading that's lost is counted, never
  hidden.
- **The over-voltage input is the mean of each millisecond,** the higher of channels 0 and 1, allowing for resistors that are 1% out.
- **The debug probe,** from the Mac: halt the safety Pico, and load it. The tool writes the loaded firmware's commit in each result.

## Your call

- The pins. Recommended: sampling by DMA, edges and the motors' bytes by PIO.

## Escalate if

- The safety Pico can't be halted for as long as the test needs without its watchdog getting in first.

## Done when

- It builds with `pixi run`, and runs in the emulator: the relay's pin is off until asked for, and off within 1.1 s of silence.
- Breaking its wiring on purpose fails that check.
- `check` passes.

## Do not

- Decide anything outside `bench/core/`.

## Notes

## Outcome

## Verdict
