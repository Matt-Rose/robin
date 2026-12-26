# 41 — Was it meant for him?

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 40, 44
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

Oversight, 25 Dec 2026, in order 14: "**He answers only speech plainly addressed to him by someone present,** and treats the rest as background."

## Goal

With a television on, or people talking to each other, he keeps quiet, and he still answers the person who's talking to him.

## Settled

- `agent/README.md`, "Was it meant for him?". The Mac drops only the plain cases, and Claude decides the rest.
- **He must work with no direction at all.** It may be missing, wrong, or his own speaker.
- **It needs the direction on every piece of sound,** which order 44 adds. If `Sound` in `src/robin/body/wire.py` doesn't have it yet, stop.
- Faces, bodies and movement are found on the Mac, with its Vision framework. Video never leaves it.
- Deciding is in `turns.py`, with no I/O, so that it can be tested by scenes.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- The numbers marked *guess* there, to be set by the scenes.
- How video reaches the Vision framework.

## Escalate if

- Anything needs more than $10 of API use.
- Vision can't be used from this project's Python, or takes over 0.1 s a frame.

## Done when

- At least 30 scripted scenes: a television, a screen that's off but shows a picture, a painting, two people talking, someone behind him, and real questions among them. **At most 1 in 20 is wrong each way,** counted separately, over 5 runs.
- The same with every direction taken away: at most 1 in 10.
- A test shows that nothing heard or seen can change a setting, whatever it says.
- What the scenes can't show is written down for the bench: the real chip's angles, and a real room.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Use a face or a voice to unlock anything.

## Notes

**From the planner, 26 Dec 2026. He'll be moved about, even in stage 1a** (the owner, by way of oversight). `agent/README.md`, "Was it meant for him?", has changed to match:

- **Nothing rests on `[[screens]]`.** Take the field out of the folder's layout and the stand-in, after asking oversight whether any real folder has one. Today it's read, and nothing uses it.
- **Screens are found by looking, each time he wakes.** If that can't be made to work, manage without, and say what it costs in the scenes.
- **No direction is kept from one waking to the next,** and all are dropped when he has been moved during one.
- **More scenes:** he's turned round while a television is on; somebody talks to him from beside the television; a tablet on a table; and every scene once with no screen found.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
