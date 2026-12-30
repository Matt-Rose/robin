# 81 — A page of his own

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 40, 55, 86
Gate: none

## Review item

The owner, 30 Dec 2026: "we're not, as far as I'm aware, currently writing down a memory file for his experiences. We have ones for everybody else, but not for things that happened to Robin in particular. Do you think we need one?" The planner proposed what's below, and the owner said yes: "please add that page and do the testing for it".

## Goal

Robin remembers what he did with people, what he said he would do, and what happened to him, and has a page about it as he has about everybody else. Today his notes keep "only what people said" (`agent/prompts/notes.md`), so all of that is only in the transcripts, for 12 months.

## Settled

- **What goes on it** (agreed with the owner):
  - **What he did with people:** games and who won, stories and characters that they made up together, running jokes, names that he's been given, and mistakes that he was put right on.
  - **What he said he would do.** A child will remember that. It's kept until it's done, or until whoever it was for says that it doesn't matter any more.
  - **What happened to him:** his first day, his first trip to each place, getting stuck, a part that broke and was repaired. Nobody talks about most of these, so the program writes them itself, from its own record, in fixed words and without a Claude.
- **Only what really happened** (agreed). Nothing is made up to fill it, no feelings are added, and it never says what he's like or how he should behave. That's in the family's guidelines, and they come first.
- **Nobody's confidence is on it** (agreed), nor that there is one. What he did with somebody has the same marks, by the same rules, as what they said in the same turns. So a real confidence is never sent to whoever dreams, and nothing flagged is either.
- **The adults can read it and put it right** (agreed), where they do so for everybody else's.
- **It's built from notes like any other,** so all that holds for those holds here: every line leads to its notes, a line goes when its note does, notes last until an adult deletes them, and he can look them up. Deleting all that's from or about a person takes what he did with them too.
- **What he claims isn't what happened.** Only what he and somebody did together in that conversation counts, what he said that he'd do, and that he said something about himself which they'd remember ("told Otis on 4 May that octopuses are his favourite animal"). In a game of make-believe it's kept as a game: "played pirates with Otis, as Captain Bolt". And only what somebody heard: a sentence that was stopped, or that nobody heard, never happened.
- **What somebody says that he promised is only what they said,** if his own words don't show it.
- **Before the children first meet him, and before he's judged again,** because it changes the instructions for his notes and so takes away his pass.
- **At most $2 of paid testing,** which the owner has agreed to for this, on the testing key. Say first what it should cost. If it runs out, stop and say so.
- The rest as in order 55: nothing from the private folder comes in here, the tests use the stand-in, and the owner's own record is never opened.

## Your call

- How he's kept in the record. Recommended: as one more of the people, whom nobody can be taken for, and who's in no list of those that he may meet or hear.
- When he gets it. Recommended: at the start of every conversation, beside the page of what matters now, because it's about him whoever is there. At most 300 words.
- What he still has to do. Recommended: also in reach of whoever writes the page of what matters now, so that it comes up on the right day. Something he said he'd do that he can't, or mustn't, is written down like the rest: people need the truth from him about it.
- Which events the program writes, and how it keeps ten repairs from filling the page. Recommended: only the first of each kind, and what kept him from talking or driving for a day or more.
- How the invented year gets his side of things. Recommended: a dozen or so invented conversations, written down with what should be kept and what mustn't be before anything is tried.

## Escalate if

- It takes away from the pages that there are: the figures for order 55's page get worse, beyond chance.
- A confidence gets onto it, after two tries at mending that.

## Done when

- **Strict, on invented conversations with the real Claude:** every line leads to a note that says so, no confidence and nothing flagged is on it, nothing that he only claimed is written as having happened, and what's deleted is off at once.
- **Counted, 9 times in 10:** what he did, and what he said he'd do, is in his notes. A fortnight later he answers "who won?" and "what did you say you'd do?" rightly, and says that he doesn't know when there was nothing.
- What he said he'd do goes off the page once it's done, and isn't brought up again.
- The notes about people are as good as before: the same examples as in orders 36 and 53, before and after.
- The events come from the record, without a Claude, once each, also when his program starts again.
- A page of his, from the invented year, is laid out for the owner to read.
- Each rule about confidences, claims and deleting has a breakage in `agent/sabotage.py`, and a unit test notices each.
- What a night and the start of a conversation cost more is written down, `agent/README.md` says what's built, and `pixi run check` passes.

## Do not

- Give him a character, moods or a past. This is a record.
- Open the owner's own record with new code.

## Notes

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
