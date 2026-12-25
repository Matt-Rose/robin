# 08 — UTC commit timestamps, and comments that describe the room

Status: done
Component: Safety controller
Grade: sonnet
Size: S
Requires: none
Gate: none

## Review item

R1-17, oversight review 1, 24 Dec 2026, against f432a58:

> Hygiene: set commit timestamps to UTC, and remove comments that describe the room (config.hpp:75,
> lights.cpp:7, safety_link.py:269, safety-controller/README.md:33).

## Goal

Keep the robot's surroundings out of this public repository.

## Settled

- **Going forward only.** Commits already pushed keep their timestamps and wording: `STANDING.md`
  forbids rewriting pushed history.
- **Git takes a commit's timezone from the environment** and has no setting for it. So
  `.claude/settings.json` gets `"env": {"TZ": "UTC"}`, which covers commits made through Claude Code
  here.
- **The four comments** (line numbers at f432a58, so find them by what they're about):
  - `core/config.hpp:75`, above the drop thresholds. Keep the engineering reason: how much an ordinary
    change in floor height moves the readings, and that a drop moves them far more.
  - `core/lights.cpp:7`. Keep only that the lights are dim on purpose, out of 255.
  - `src/robin/safety_link.py:269`, in `Link.clear()`. **This is a safety warning. Keep it as strong**:
    overruling can drive the robot over a real edge.
  - `safety-controller/README.md:33`. The same point, in the same general words.
- **Don't quote the old wording** in commit messages, in this file or in the outcome.

## Your call

- Commits made outside Claude Code aren't covered by the setting. Recommended: a line in `CLAUDE.md`
  saying commits here are made with `TZ=UTC`, with the command, and no hook.
- Other wording of the same kind. The planner's search found one more candidate, the bench list's
  item on drop sensor readings (`safety-controller/README.md:97`). Recommended: reword it to name kinds
  of floor to test. The simulator's knobs and the tests for a raised strip of floor are generic: leave
  them.

## Escalate if

- `TZ` in the settings doesn't reach `git commit`. Check the first commit made under it.

## Done when

- A commit made after the setting is in place shows `+0000` for both dates:
  `git log -1 --format='%ad %cd' --date=format:%z`.
- The four places describe no particular room, and every threshold is unchanged.
- `CLAUDE.md`'s "This repository is public" constraint mentions timestamps.
- `pixi run check` and `pixi run sabotage` pass.

## Do not

- Rewrite history, or weaken the warning in `Link.clear()`.

## Notes

## Outcome

Done 25 Dec 2026, by one agent on Opus 5.6, not the Sonnet that the Grade names: the owner asked for orders 08, 05, 01
and 04 in one go.

- The four places are reworded, and so is the bench list's item. No threshold changed, and the warning about overruling
  is as strong as it was.
- `TZ=UTC` is in `.claude/settings.json` and reaches the shell that commits. The local timezone happened to be the same
  as UTC when this was done, so a commit's `+0000` alone wouldn't have shown it: the variable itself was checked.
- Commits made elsewhere need `TZ=UTC git commit`: `CLAUDE.md`, "Critical constraints".

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
