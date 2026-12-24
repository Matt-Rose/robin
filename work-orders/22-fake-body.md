# 22 — A body to talk to, on a Mac

Status: queued
Component: Pi's side
Grade: opus
Size: M
Requires: 20, 21
Gate: none

## Review item

Order 13's design, `body/README.md`: "The building orders are 20 to 26."

## Goal

`pixi run fake-body`: the real program with a Mac's microphone, speaker and camera and the simulated head, so that
order 14 and the owner can try him before any hardware arrives.

## Settled

- `body/README.md`, "How it's tested without hardware".
- A key press stands in for the wake word. It exists only here, in `test/`, and never in the package.
- Whatever it hears stays in memory.

## Your call

- How to draw the face. Recommended: coloured dots in the terminal.
- What answers when order 14 doesn't exist yet. Recommended: a small Mac end that repeats back what it heard, and
  goes through a few looks.

## Escalate if

- The devices need something that this project's Python can't use on a Mac.

## Done when

- It runs on the owner's Mac: press the key, see the blue lights, speak, hear it back, and see the eyes open.
- It prints the delay that this side adds, measured as the design says.
- Pulling the network, the head or a camera, each by a key, does what the design's table says.
- `body/README.md` says how to run it.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Record anything to disk. Call Claude.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
