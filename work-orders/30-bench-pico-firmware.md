# 30 — The bench Pico's firmware

Status: done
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

Done by one agent on Opus 5.6, 26 Dec 2026, in an emulator only. The wiring is in `bench/README.md`, "The bench Pico".

- **The relay's pin** is off until asked for, off 1.0 s after the Mac goes quiet, and let go when a hung program is restarted.
- **Readings and times:** 10,000 a second on each channel with none lost, and every pulse and byte stamped to within 10 microseconds of when it happened. If the Mac or
  the program can't keep up, it says exactly how many it lost.
- **A plain Pico, not a Pico 2,** because of the E9 fault. For hardware to buy.
- **Serial ports and an interrupt, not PIO,** as recommended, for the edges and the motors' bytes. Two lines and two serial ports, and it's simpler.
- **No escalation:** a halted safety Pico is restarted after 50 ms, which is long enough for the relay test. To load it, the probe turns its watchdog off first.
- **The probe's part has never run.** It's tested with a program that pretends to be OpenOCD, so its commands may need correcting on the first day.
- **The code review found one fault, fixed:** the bench Pico holds the safety Pico in reset while nobody talks to it, so the probe could never have reached it.
- **Run the emulators one at a time.** Each reinstalls the same Node packages as it starts.

## Verdict
