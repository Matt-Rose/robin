# 36 — Memory

Status: queued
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

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
