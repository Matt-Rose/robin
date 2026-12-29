# 43 — Staying awake for longer

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 41
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

Oversight, 25 Dec 2026, in order 14: "**He can stay awake for longer than a conversation,** to join a game on the floor or help with something
that takes a while."

## Goal

Asked to play or to help, he stays, takes his turn, and stops when he should.

## Settled

- `agent/README.md`, "Staying awake for longer". It starts only when somebody who's there asks after his name.
- **The Pi's rule of 60 s without speech stands.** He asks at 45 s. A longer limit is the owner's to give.
- He may speak without being spoken to only while a spell lasts, and only to take his turn, to ask at 45 s, or to say that it's ending.
- Watching for movement is done on the Mac. A still goes to Claude at most every 30 s, and 40 an hour.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

- **He knows who's playing, those who say nothing included** (the owner, 28 Dec 2026). He asks at the start, and takes what the interface says of who's in the room as evidence, once there is any (order 57). He works without it.

## Your call

- How movement is noticed. Recommended: how much changes between small frames, before anything cleverer.

## Escalate if

- An hour costs over $2, or testing needs over $5.
- He takes his turn at the wrong time more than 1 time in 5, in the scenes.

## Done when

- Scripted games of an hour, in quick time: he never sleeps while people answer him, always sleeps within 65 s once they stop, and says so each time.
- In the scripted games, somebody who never speaks still gets their turn, and somebody who joins or leaves half way is counted right, 9 times in 10.
- Tests of each ending: goodbye, the switch, the quiet spell, two hours, and the spending cap.
- Asked by somebody on a television, he doesn't start.
- What an hour really costs is in `agent/README.md`.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Change `QUIET` in `src/robin/body/attention.py`.

## Notes

**From oversight, with the owner's agreement, 29 Dec 2026: what leaves the house.** A still goes to Claude only inside a session that a person opened, by saying his name or by starting a game or a longer spell. It closes on his goodbye, after a time limit, or when everybody has left. Never because he moved by himself: then the Mac may only tell his mind small facts, in words. Until this order only his name opens one.

**He never sets off by himself yet** (the planner, 29 Dec 2026). He goes when somebody asks, or an adult sends him from the page, and nothing else calls `go`. Whichever order first lets him want to go somewhere has to forbid it in quiet hours, unless the owner says otherwise. His body doesn't know about quiet hours, so his mind has to.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
