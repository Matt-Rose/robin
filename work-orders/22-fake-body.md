# 22 — A body to talk to, on a Mac

Status: done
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

- With pretend devices, shown by its tests: press the key, the blue lights come on, speech goes in, it comes back, and the eyes open.
  *Changed on 29 Dec 2026, from "It runs on the owner's Mac": see the Notes.*
- It prints the delay that this side adds, measured as the design says.
- Pulling the network, the head or a camera, each by a key, does what the design's table says.
- `body/README.md` says how to run it.
- `body/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Record anything to disk. Call Claude.

## Notes

**It closes on its tests** (the owner, 29 Dec 2026, passed on by the interface chat). The owner will still try it live, but doesn't expect that to
change a hardware choice, and those are what the big review depends on.

**Still unknown until somebody has:** the delay on real devices, and whether a Mac's real microphone, speaker and camera work with it at all.
How to try it: `body/README.md`, "Trying him on a Mac". If that finds a fault, it gets an order of its own.

**It can be any Mac with an Apple chip,** not only the one that he'll live with. A fresh clone was tried on 28 Dec 2026, with pretend devices: it installs, starts and answers.

**His voice's way from the Mac to the speaker was built here,** because "hear it back" needs it, and no order had it: `speak`, the sound,
`speak_end`, `hush` and `speaking`, in `src/robin/body/voice.py`. Order 23 says what's left.

## Outcome

Closed 29 Dec 2026, on Opus 5.6. Built, and works with pretend devices: `pixi run fake-body-pretend`. **Never with real ones.**

- **Waking, talking, answering, and pulling the network, the head, a camera or the sound** are in `test/unit/test_body_fake.py`.
- **It prints the delay that this side adds.** With pretend devices that says nothing about real ones.
- **It has grown since,** for later orders: wheels and a lidar, faults by name, and speech from a file. `body/README.md`, "Trying him on a Mac".

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
