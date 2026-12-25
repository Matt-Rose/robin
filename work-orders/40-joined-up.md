# 40 — All of him, in the body on the Mac

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 22, 34, 35, 36, 37, 38, 39
Gate: owner review

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

Say "Hello Robin" to the fake body, talk with him, and see him look at things. The whole of stage 1a's conversation, but for the hardware.

## Settled

- `agent/README.md`: "One turn", "Looks and movement are marks", `take_picture`, "What the Pi needs from this program", "When something goes wrong", and "Delay".
- He joins through `Mac` in `src/robin/body/mac.py`. Nothing under `src/robin/body/` changes: ask the Pi's side, through `MESSAGES.md`.
- **Until order 41,** every sentence while he's awake is taken as meant for him unless Claude lets it pass.
- **What's wrong with him:** "What he says is wrong with him", from the Pi's `trouble` messages until order 29's list exists. The check fails a sentence that makes a fault up.
- Pictures are made smaller before they're sent, and dropped at the end of the conversation.
- **The delay is measured, not added up:** from the end of a sentence to his first sound, as `body/README.md` says.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- The size of a still. Recommended: about 1,600 tokens, or bigger if he's asked to read something.
- The rules for the ordinary looks.

## Escalate if

- Something needed isn't in the messages that cross, and the Pi's side can't add it.
- The measured delay is over 3.0 s, 19 times in 20, once the design's list of remedies has been tried.

## Done when

- `pixi run fake-body` finds this program, and the owner has talked with him.
- At least 100 made-up exchanges give the delay's median and 19-in-20 figure, and they replace the guesses in `agent/README.md`.
- A simulated run of each line in "When something goes wrong" does what the table says.
- Called by name in the middle of an answer, he stops within 0.3 s, and Claude is told at the next turn what was heard.
- 3,000 random runs, from seeds, send nothing unsigned, no `stay` outside a conversation, and no picture that came from video.
- Tests: a new fault is offered to him once, then only if it gets worse, and the whole list if he's asked how he is.
- Once the settings say `commissioned`, restarted at login and after a crash, by the Mac. Before that he starts only by hand, and stops after 30 minutes if it's `--supervised`.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Let a child talk to him, except in a supervised experiment: `agent/README.md`, "How we'll know it's good".
- Spend more than $5 of testing credit.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
