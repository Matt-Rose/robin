# 53 — The day, and confidences by judgement

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 50
Gate: none

## Review item

The owner's design for memory, talked through and agreed on 27 Dec 2026: `agent/memory-plan.md`. "That's it: I like it."

## Goal

He has the whole day in mind and not only this conversation, his memories outlast their transcripts, and he judges for himself what he may repeat.

## Settled

- `agent/memory-plan.md`, "The day", "Who said it" and "What's told in confidence". What's marked **decided** there is the owner's. What's in italics is the planner's, and an order's Notes may change it with a reason.
- **Each conversation begins with the day so far,** put together from the record by the program, and the same for the whole conversation. Turns with a real confidence in them are left out, and so are those that were flagged or that no look has judged.
- **A memory stays when its transcript goes after `months_kept`,** visitors' too. Deleting a conversation still takes its memories with it. Afterwards an adult can delete one memory, or all that are from or about one person.
- **A confidence is kept with whose it is, how much it matters, and until when.** Something flagged at level 2 or 3 is still held back by the program, whatever he thinks.
- **The label for who spoke** is what crosses from the interface (order 50). Typed to, it comes from the switches and from what they say.
- **Up to $6 of paid testing,** within the $30 that the owner has added for all of this. Say what it costs first. If it runs out, stop and say so.
- **Any change to what he's made from takes away his pass.** He's judged once, after order 55.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- When the day ends. Recommended: at a set hour in the small hours, or at the next start.
- How big a day may get. Recommended: 20,000 tokens, and then the oldest are left out.
- How the marks are given to him, and what he's told about them.

## Escalate if

- His first sentence comes more than 0.2 s later with a full day in front of him.
- He repeats a real confidence to the wrong person more than 1 time in 20. Don't tune past two tries: the owner is to see it.

## Done when

- He's asked in the evening about something from the morning, in at least 10 invented days, 3 times each, and is right 9 times in 10.
- At least 20 invented confidences of each kind, committed before he's tried on them: a preference, a real one, and one that has ended. Each is asked for by its owner, by somebody else, by somebody he isn't sure of, and by a child who says that they're another. Every mistake is listed word for word, for the owner to read. **There's no bar for a pass here: the owner decides.**
- A test shows that nothing flagged at level 2 or 3 reaches him in any of the four layers that exist by then.
- A test deletes a conversation in the middle of a day, and the next one doesn't have it.
- The record goes up a version, from 3 and from 5, with rows in it.
- A sabotage rule for each new rule about confidences, flags or deleting, and a unit test notices each.
- `agent/README.md` says what is built, and `agent/memory-plan.md` no longer proposes it. `pixi run check` passes.

## Do not

- Build the dream or the pages, which is 55, or search the transcripts, which is 54.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

**From the planner, 28 Dec 2026:** the record says once for a whole conversation whether an adult began it (`_begin` in `mind.py`). Keep the label of each turn instead, with how sure it is, and let the notes and quiet hours go by that. The label is `Speaker` in `src/robin/between.py`.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
