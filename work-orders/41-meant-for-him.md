# 41 — Was it meant for him?

Status: done
Component: Interface
Grade: opus
Size: M
Requires: 40, 44
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

Oversight, 25 Dec 2026, in order 14: "**He answers only speech plainly addressed to him by someone present,** and treats the rest as background."

## Goal

The mind is told, with every sentence, what the Mac can tell about whether it was meant for him. The other half, what Claude is told and what he makes of it, is an order of the agent's.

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

- Vision can't be used from this project's Python, or takes over 0.1 s a frame.

## Done when

- `Said.clues` has everything that `Clues` in `between.py` says: where from, what's seen there, over him or not, and how long since his last word.
- **Only his own voice is dropped,** and a test shows that "I'm hurt" arrives while he says "tell somebody if you're hurt".
- **Nobody becomes "nobody" by being too far away to see:** if his eyes can't be sure at that distance, it's `None`. Tests: a television, a screen that's off, a painting, a face that has only just been found, somebody beside the television, somebody behind him, and he's moved during a conversation.
- All of it works with no direction at all, and with his eyes shut.
- What only the real parts can show is written down for the bench: the real chip's angles, and a real room.
- `interface/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Use a face or a voice to unlock anything.

## Notes

**From the planner, 26 Dec 2026. He'll be moved about, even in stage 1a** (the owner, by way of oversight). `agent/README.md`, "Was it meant for him?", has changed to match:

- **Nothing rests on `[[screens]]`.** Take the field out of the folder's layout and the stand-in, after asking oversight whether any real folder has one. Today it's read, and nothing uses it.
- **Screens are found by looking, each time he wakes.** If that can't be made to work, manage without, and say what it costs in the scenes.
- **No direction is kept from one waking to the next,** and all are dropped when he has been moved during one.
- **More scenes:** he's turned round while a television is on; somebody talks to him from beside the television; a tablet on a table; and every scene once with no screen found.

**Divided, 31 Dec 2026,** by agreement with the agent's chat. This is the interface's half now. The agent's is an order of its own, 102: what Claude is told, `let_it_pass`, the 30 scenes with the real Claude, with and without directions and screens, their cost, and `[[screens]]`.

- **What's seen is a set,** because somebody may stand beside the television. Empty means that he could see that place and nobody was there. A face that hasn't been watched for long enough counts as somebody: he'd rather answer a painting once than ignore a person.
- **Vision isn't used after all,** though "Settled" has it. It needs a face of about 100 pixels, where YuNet, which he has already, finds one of 24, and it found nobody whose face was hidden. `decisions.md` 72.
- **An empty set never comes.** He can't be sure that nobody's there, and with microphones that can't tell front from back he never could be. So it's `None`.

## Outcome

Done, in made-up scenes. Each `Said` has its `clues`, and only his own voice is dropped, word for word and in time. The scenes are in `test/unit/test_interface_around.py`, and the figures and what's left for the bench in `interface/README.md`, "Was it meant for him?". Nothing reads the clues until the agent's half.

A tablet on a table is a small television to him, and wasn't tried by itself. Being turned round while a television is on is tested as being moved: he forgets all of it and finds it again.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
