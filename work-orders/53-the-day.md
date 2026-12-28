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

**Amendment from the owner, passed on by the planner, 28 Dec 2026: a confidence told in front of somebody else is permitted for that person too.** So a confidence is kept with whose it is *and who was there when it was told*, and he may talk about it with any of them, as with its owner.

- **Somebody counts as having been there only if that was fairly sure:** they spoke in that part of the conversation under a sure label, or somebody said that they were there. A guess doesn't count, and neither does being there earlier or later. A wrong guess here would let a secret out.
- **"Fairly sure" is one threshold in one place, in the mind.**
- **Who is seen or heard in the room without speaking comes from the interface later** (order 57). There's to be a place for it: the people present may come with a turn, and there are none today. `between.py` isn't changed for more than that.
- **It doesn't loosen what's flagged at level 2 or 3:** the program still holds that back from everybody.
- **More invented confidences, committed before he's tried on them,** at least 10 of each: somebody who was there asks; somebody who was there only before or after asks; and somebody claims to have been there who wasn't. They're listed like the rest. And a sabotage rule for the new rule.
- The $6 limit is unchanged. If the extra cases don't fit in it, stop and say what they'd cost.

**What was settled of "Your call":** the day ends at 4 in the morning. It holds at most 60,000 letters, which is 20,000 tokens or fewer. Each confidence comes with `how_much`, `whose`, `told_in_front_of` and `until`, and `agent/prompts/body.md`, "What's told in confidence", says what they mean.

**Changed from the plan, and why:**

- **A level 1 no longer holds a note back,** because only 2 and 3 are settled as the program's. An everyday upset is now a confidence like any other. Its turn still stays out of the day, as the plan says of any flag.
- **Everything in a conversation after words that were flagged at 2 or 3, or that no look judged, stays out of the day too.** "And he did it again" would give it away.
- **`agent-forget --keep` has gone,** because every note is kept now.
- **Somebody who was there has to be named by whoever takes the notes, and to pass the program's own test.** Neither alone is enough: the first may guess, and the second can't tell that somebody came in a moment later.
- **The check before he speaks is told whose a confidence is, and who's asking.** The plan leaves the checks as they are, and where they are. But the check stopped him from telling people what was theirs to hear, because it couldn't know that. So once he has looked up a confidence, it gets that note with its marks, the program's label for the asker, and one more page, `agent/prompts/confided.md`. It still judges by itself. When there's no such note, it gets exactly what it got before, so what it was proved with still holds.
- **An old note that was private, and whose conversation has gone, stays held back for good.** Nobody can tell any more whether it was flagged.

**What each paid run should cost at most, said before it.** All with the stand-in, judged by Haiku, on the testing key:

| Run | At most |
|---|---|
| Practice confidences, `confidences-practice.toml`, to find faults: up to 4 times | $0.20 each |
| The days, 3 times each | $0.50 |
| The confidences, 276 questions, once each | $1.83 |
| The same again, if his instructions have to change | $1.83 |
| His first sentence, with a full day and with none | $0.80 |

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
