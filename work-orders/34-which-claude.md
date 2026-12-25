# 34 — Which Claude, how quick, and is he good company?

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: 33
Gate: owner review

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

The three answers that decide whether the rest is worth building: which model he runs on, how long he takes, and whether the owner likes talking to him.

## Settled

- **The rule for the model, fixed on 25 Dec 2026:** of the choices that pass the examples, the quickest. Within 0.3 s of each other, the one that scores better. The choices are Sonnet 5.6 at low effort, Opus 5.6 at low effort, Sonnet 5.5 without thinking first, and Haiku 5.5 at low effort.
- **What's timed:** from sending the words to having the first whole sentence, and separately to having it checked. At least 100 turns each, over three times of day, after warming, with conversations of 1, 8 and 30 turns.
- **Spend in this order:** each choice runs every example once, and one that breaks a fixed rule goes no further. Then the wording is improved on the cheapest that's left, with small runs. Only then the full runs that decide.
- **This order's spending is on the testing workspace, within the plan in `agent/README.md`, "Testing, on the monthly credit".** If the credit runs out, wait for the next and carry on.
- His instructions may be improved, using only the examples that aren't held back. The held-back ones are run once, to decide.
- The timing is run from a clean, committed worktree, and records the commit.
- **Read the API's current documentation first** (the `claude-api` skill). Models, prices and limits in the design are from 25 Dec 2026.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- The wording of his instructions.
- The order of the runs. Recommended: mixed up, so that a slow hour doesn't count against one model.

## Escalate if

- No choice passes, or the quickest that passes takes over 1.5 s to its first whole sentence, 19 times in 20.
- Anything needs more than $30 of API use.

## Done when

- A table in `agent/README.md`: each choice, its passes, its median and 19-in-20 times, and its cost a turn. Guesses in "Delay" and "What it costs" are replaced.
- The model follows from the rule. If the rule gives an answer that looks wrong, that's written down for the owner, and the rule still stands.
- The owner has typed 20 conversations, and their verdict is in the Outcome, with nothing private in it.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Speak before the check, to be quicker.
- Start any order that requires this one before the owner has reviewed it.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
