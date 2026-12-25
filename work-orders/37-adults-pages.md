# 37 — The adults' pages

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 35, 36
Gate: owner review

## Review item

Order 14, "Done when": "**The adults of the household can read everything said to him,** and the design says how."

## Goal

Pages on the home network where the adults read conversations, deal with flags and requests to forget, delete, change settings, and mark answers good or bad.

## Settled

- `agent/README.md`, "The adults can read everything" and "The private folder".
- **A separate program from him,** with its own start. It may be up when he's down, and the other way round.
- **A password for each adult,** kept only as a slow hash. TLS. Wrong guesses are slowed down. No page, picture or count is given without signing in.
- **It can't be reached from outside the home network,** and he can't change anything through it.
- **The page shows everything,** what the check stopped included, and marks what he never said aloud.
- Settings are written to the private folder's own files, checked by the same loader first, and the old file is kept.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- The library. Recommended: pages made on the server, with as little JavaScript as possible.
- The look. Recommended: plain, and good on a phone.

## Escalate if

- It would need to be reachable from outside the home.
- Writing a settings file loses the comments that people have put in it.

## Done when

- Tests: every page and picture refuses somebody who isn't signed in; a request from another site can't change anything; a bad setting is refused and the old one still works.
- Deleting a conversation says that backups hold it for up to 14 days.
- "Good" or "bad" beside an answer writes an example in the private folder that the judge can read.
- `/security-review` has been run on it, and what it found is dealt with.
- The owner has used it on a phone.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Let anybody but an adult sign in.
- Put it on the internet.

## Notes

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
