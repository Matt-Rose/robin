# 91 — His mind, laid out for the next person

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 69, 81, 83, 85, 86
Gate: none

## Review item

The owner, 30 Dec 2026, for every part before the review: "My belief in computer programming is that the core skill in the craft is seldom in figuring out how to tell the computer to do something but instead in using the logic of the code to clearly explain to the next person (maybe yourself in six months) why its doing what does."

## Goal

Somebody who has never seen `agent/` and `src/robin/agent/` can find where a rule is, read it by itself, and see why it's there. Nothing that he does changes.

## Settled

- **It's the last of the agent's orders before "it's done" under "For oversight".** The mind itself is order 86, which comes first because others build on it.
- **A reader who knows nothing of it comes first,** the planner's own choice of one read-only agent: it's given five questions of the kind that a reviewer would ask ("where is it decided that a phone rings?"), and says where it got lost. That's the list to begin with, and the same questions are asked again at the end.
- **`store.py` is the first suspect:** 2,885 lines, and it does the tables, their upgrades, and what each part asks of them. An upgrade that has once run on the owner's Mac never changes, not by a letter.
- **No change in what he does, says, asks of Claude or writes down.** The fingerprint of a pass stays the same to the letter. If a prompt could be clearer, it goes into the Notes and not into the code: changing one costs a pass.
- **Small commits, one idea each.** Each breakage moves with its rule and is still noticed. None is dropped.
- **Comments and documents give the reason for what's there now.** The story of how it came about is in `decisions.md` and in git.

## Your call

- What's worth doing. What's clear already is left alone, and "smaller" isn't the aim: a file of 800 lines that does one thing is fine.
- Whether `agent/README.md` is still one document. It has over 1,200 lines.
- The breakage list, `agent/sabotage.py`, has over 7,800 lines. It may be kept beside the rules in several files, if a rule is easier to find that way.

## Escalate if

- Something can only be made clear by changing what he does.

## Done when

- The reader's five questions are answered without getting lost, by one that hasn't seen the first answers.
- `pixi run check`, `test-all` and all of `agent-sabotage` pass, and both fingerprints are unchanged.
- A record from each earlier version is still upgraded to the same tables, to the letter.
- `CLAUDE.md` and `agent/README.md` fit what's there.

## Do not

- Mend a fault on the way without a commit and a test of its own.
- Touch what crosses in `between.py` without the interface's chat.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
