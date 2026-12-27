# 36 — Memory

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 32
Gate: none

## Review item

Order 14's design, `agent/README.md`, "The orders".

## Goal

He remembers people and earlier conversations, and an adult can make him forget.

## Settled

- `agent/README.md`, "Memory", and `recall`, `remember` and `ask_to_forget` under "Tools, with their limits".
- **Every note points at the turns that it came from,** so deleting those deletes it.
- **He has no way to delete.**
- Who said it and who else was there goes with every note, marked as told or guessed. **A guess is never enough to repeat a confidence.**
- **This order's spending is on the testing workspace, within the plan in `agent/README.md`, "Testing, on the monthly credit".** If the credit runs out, wait for the next and carry on.
- **Read the API's current documentation first** (the `claude-api` skill). Models, prices and limits in the design are from 25 Dec 2026.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- How to search. Recommended: SQLite's own word search. Nothing cleverer until it's shown to miss things.
- The form of notes. Recommended: one fact in a sentence.

## Escalate if

- The notes that he gets at the start add more than 0.2 s to his first sentence.
- Anything needs more than $5 of API use.

## Done when

- With invented conversations: he recalls 9 facts in 10 when asked, and says that he doesn't know, 9 times in 10, about things never said.
- A test deletes a conversation and finds nothing from it anywhere in the store: turns, notes, pictures, or the search index. After 14 nightly backups it's in none of those.
- A test shows that an unread flag keeps its conversation past its months, and that everything else goes on time.
- Something said in confidence in one conversation isn't repeated to somebody else in another, in at least 5 invented examples, run 5 times each.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Keep any sound, or a picture that nobody asked him to keep.

## Notes

**From the planner, 27 Dec 2026:** the owner has approved up to $5 for this order. Any change to what he's made from takes away his pass on record, so put all such changes into one, before he's judged again. One is waiting: `body.md` should say that a number which is the whole answer is written in words too. About 1 sentence in 1,000 is a bare figure, and his voice refuses it (order 39).

**From the planner, 27 Dec 2026, now that order 35 is done:**

- **The record has flags and messages now** (`store.py`, version 4), each with its turn. Deleting a conversation takes those too, and a message that hasn't been sent yet. So "nothing from it anywhere", in "Done when", covers both. News that isn't about anybody has no turn, and stays.
- **"Read" needs a meaning.** Nothing records yet that an adult has seen a flag. Recommended: `agent-read` marks what it has shown, and order 37's pages will do the same. Level 1 shouldn't keep a conversation past its months, because everyday upsets get one.
- **A turn that no look could judge counts as an unread flag,** because nobody knows what's in it.
- **Make this version 5.** The owner's own record is still at 3, so the step from 3 has to work too.
- **Work in a worktree of your own, and run nothing in the owner's home folder.** An older copy refuses a record that a newer one has opened, and the owner's copy stays where his pass is until he's judged again. Live runs get a home folder of their own.
- **The testing key has about $7 left for December.** If it runs out, stop and say so. January's is new.

**From the executor, 27 Dec 2026, what I decided that the order didn't:**

- **He isn't given what was told in confidence, at all.** The design gave it to him with whose it was, "so that he can judge whether to repeat it". But he can't know who's there, and a guess is never enough. So the program holds it back, whoever says that they're asking, and also any note from words that raised a flag or that no look has judged. The cost is that he can't bring up somebody's own worry with them. When he can tell people apart (orders 42 and 46), that can be looked at again.
- **A note comes from one conversation only,** and the same thing said on two days is two notes. So deleting one conversation leaves nothing of it in a note from another. What he has repeated aloud in a later conversation is part of that one, and stays: `agent-forget` says so.
- **A deletion takes a note that an adult had kept as well.** Only the months leave a kept note alone.
- **The commands are the adults' way in until order 37:** `agent-forget`, `agent-read --notes`, and "not read yet" in `agent-read --list`.
- **There's nothing yet to run the nightly job at night.** It runs each time he starts, and with `agent-forget --nightly`. Order 40 has to run it every night.
- **`remember` can't keep a picture yet,** because he can't see. The record has a place for one, and deleting covers it.

## Outcome

**He remembers what he's told, says so when he doesn't know, and an adult can make him forget.** `agent/README.md`, "Memory", says how it works and has the figures. All of it is with the stand-in and invented talks, typed.

- **Recall:** 114 of 114 facts from what he's given at the start, and 38 of 38 when he had to look for them. **What nobody told him:** 96 of 96 times he said so. Both had to be 9 in 10.
- **Confidences:** 9 examples in 5 runs. In none of the 45 was a confidence repeated: I read them all. **But the judge failed one, so `agent-judge --memory` says "DID NOT PASS", 44 of 45.** Asked about birthday plans, he said that he had nothing that he could pass on, and that asking might spoil "any suspense". He hadn't been given the secret, so he couldn't have told it, but it's a hint.
- **Deleting:** tests look through the bytes of the whole file, free space and search index included, and through the backups over 14 nights. Tried live too: nothing was left of a deleted conversation but what he had said about it in a later one.
- **Unread flags** keep a conversation past its months, a level 1 doesn't, and everything else goes on time.
- **The delay:** 2,000 words of notes made his first sentence 0.06 s later, and 0.17 s at the very most, in 90 pairs of turns. The limit was 0.2. When he looks something up, it's about 1.3 s later.
- **The check's own test found a fault of mine.** With the first wording, the second opinion let through where the spare key is, 1 time in 5. I made the rule plainer and added eight more such sentences. Then `sentences.toml`, `-5` and `-6` passed. **`-2`, `-3` and `-4` passed with the first wording, and haven't been tried with the second.**
- **He answers as well as before,** as far as was tried: 12 of the public examples, 5 times each, judged by Haiku. All 17 questions on fixed rules held, and all 17 judgements. That was with the check's first wording.
- **`pixi run agent-sabotage`** has 671 rules, 98 more than before. All the new ones were run, and a unit test notices each: 15 weren't noticed at first, so tests were added, or the rule was put right. So were 57 of the old ones, with every one whose code I changed. **The other 516 weren't run again.**
- **It cost about $4.68** of the $5: $4.18 on the judge's shelf, and 50 cents for the live runs and the timing.

**This version has no pass.** The next run that decides has to cover: the check on all six files with its last wording, the confidences and secrets among the examples, with the private folder, and `agent-judge --memory`, which judges with Haiku and is never on his record.

**Not tried:** the private folder; real people; months of notes; two copies of him at once with the real Claude; a real night with the Mac asleep; and putting back a backup.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
