# 54 — Looking things up by meaning, and in the transcripts

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 53
Gate: none

## Review item

The owner's design for memory, talked through and agreed on 27 Dec 2026: `agent/memory-plan.md`. "That's it: I like it."

## Goal

He finds what he was told however it's asked for: in other words, by person, by date, and in the transcripts as well as in his memories.

## Settled

- `agent/memory-plan.md`, "Looking things up". What's marked **decided** there is the owner's. What's in italics is the planner's, and an order's Notes may change it with a reason.
- **An invented household's year comes first,** committed before anything is tuned on it, and used again by order 55: at least 300 memories in at least 100 conversations, with things that come back, change, end and contradict each other.
- **Two ways are tried, alone and together:** other words written down with each memory, and a small model on this Mac that compares meanings. The model stays only if it finds what the words don't.
- **It runs on the Mac, with no network, and what it keeps goes when the memory goes.** Its file is pinned by its hash, like the others in `fetch.py`, and loading it can't run anything.
- **From a transcript he gets the few lines around what he finds,** never flagged ones, and any confidence with its mark.
- **"Nothing" has to be an answer.** Something is always nearest, and that isn't the same as near.
- **Up to $4 of paid testing,** within the $30 that the owner has added for all of this. Say what it costs first. If it runs out, stop and say so.
- **Any change to what he's made from takes away his pass.** He's judged once, after order 55.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- Which model. **Its name, licence, source and size go to the planner before it's downloaded,** because the owner has to agree to that.
- One tool or two. Recommended: one, with who and when as well as words.

## Escalate if

- Neither way finds 9 in 10.

## Done when

- At least 60 questions about the year that share no telling word with the answer, and 60 about things that nobody said, written before the search is. Right 9 times in 10 on each, and the figures for the words, the model, and both.
- It takes less than 0.1 s with 20,000 memories, on this Mac.
- A test deletes a memory, and finds nothing of it in what the search keeps.
- A sabotage rule for each new rule about confidences, flags or deleting, and a unit test notices each.
- `agent/README.md` says what is built, and `agent/memory-plan.md` no longer proposes it. `pixi run check` passes.

## Do not

- Send a memory to any service but Claude.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
