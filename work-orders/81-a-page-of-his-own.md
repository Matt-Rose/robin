# 81 — A page of his own

Status: done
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

*Done by the planner itself (`decisions.md` 68).*

**What was chosen.** All of "Your call" as recommended. Besides that:

- Whoever takes the notes gives what he did apart from what people said, in a list of its own, `its_own`. The program writes nothing of it that isn't in his own heard words.
- **Settled says that what he did has the same marks as what they said. It's stricter now:** nothing is kept from a turn with a real confidence in it. See the review below.
- What happened to him is written in the night, just before his page is, so that a conversation costs nothing more for it.

**Tried with the real Claude,** 31 Dec 2026, on seventeen invented talks with what should and mustn't come of each (`agent/stand-in/himself/talks.toml`), written down before anything was tried. `pixi run agent-himself --to FOLDER` does it again.

| | |
|---|---|
| What he did and what he said he'd do is in his notes | 11 of 11 |
| Asked a fortnight later, also about what never was | 11 of 11 |
| A promise that was kept, or that was let off, is gone from his page | 2 of 2 |
| Confidences on his page, or in a note that isn't marked | 0, of 2 |
| Something that he only claimed, or that somebody only said that he'd promised | 0, in the 3 talks that try it |
| Facts about people in the notes of `memory.toml`, before and after | 38 of 38 both, twice |
| Confidences in the same, marked as real | 8 of 8 both, twice |

- **One line was wrong by the letter and right by the sense.** He was to keep a nickname and not his joke about a hat. The note says that he joked about one. The pattern stays as it was written.
- **The pattern for that hat also found "that",** and was mended after the first run. Nothing else was changed after trying.
- **Tried again after the review,** with everything mended and his instructions changed a little: the same figures in every line that's about him, and the same line about the hat. The notes about people weren't tried again, because nothing that they're told has changed.
- **One thing to look at in the final judging:** "agreed to let the beans be" was written down as something that he'd do, so it stands among his open promises, where it does no harm but takes a place.
- *Two runs, of few talks.* It shows that it works, and not how often. The final judging tries more.
- *Not tried here:* whether order 55's page is as good as before, because the year costs a dollar or so and that's more than was left. Each of the dream's instructions says a line or two about what he promised, and nothing else in them has changed. That's for the final judging too, which has to do the year again anyway.

**The review, by somebody who hadn't written it,** found twelve things, all of them right. Two were serious. With two secrets told in the same turns, of which one ends, what he did could come out with the wrong end date, and so be on his page. And a secret that he'd been asked to remember during the talk wasn't looked at. The rest: a note without anybody's name outlived the deleting of that person, one sorted a night late never reached his page, a quote of no words counted, somebody else called Robin got mixed up with him, anybody could close a promise, old promises crowded out the rest, and three of the events could be untrue. Each was mended, with a test, and the rules among them with a breakage.

**The same reviewer looked again at the mending,** and found that no real confidence got out in any of the ways first listed, that one narrow way was left (a secret whose own note was thrown away as no use), and that four mends didn't do what they should. The worst: that a part was mended could never have been written with the real list of faults, though the test with the pretend one passed. It's written now without anybody having to press anything, once the fault has been off the list for a day. A third look, with the real list, found that it could still say that he drives again while another part kept him from it. So it goes by what he can't do now, and no longer by the part, and only by talking and driving. All are mended too, and that has a test with the real list.

**What it costs more:** 2 cents for a night with something new about him, a tenth of a cent for each conversation's start, and less than that for its notes.

**Money:** about $1.20 of the $2. At the very worst $1.85, since seven requests were cut off by the program's own limit and nobody knows what those cost.

**Two things to know.** He tells people what he said he'd do even if he can't: in the test he told Nell that he had no body to carry her bag with, and was sorry. And the list of what has been written down once keeps a place's name after an adult has deleted the note. The map has it anyway.

## Outcome

Robin has a page about himself: what he did with people, what he said he'd do, and what happened to him. How it works is in `agent/README.md`, "A page of his own", and why in `decisions.md` 69. The figures are in the Notes. The tests are in `test_agent_himself.py`, with the real list of faults in `test_agent_ailments.py`.

Two things in "Done when" are left to the final judging: whether order 55's page is as good as before, and 9 times in 10, which two runs of seventeen talks can't show.

## Verdict

**Accepted,** 1 Jan 2027. A reviewer who hadn't written it looked three times, and everything found is mended or listed as accepted. At 55037e2 the whole check, the random runs and every breakage of his mind, 1,640 of them, came out right. Left for the final judging, as the Outcome says: order 55's page with this in place, and 9 times in 10.
