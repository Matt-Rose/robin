# 37 — The adults' pages

Status: done
Component: Interface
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
- **A passkey for each adult, and no password** (the owner, 28 Dec 2026: "I can just display a QR code from the command line for the initial login and passkey setup and from then on that should be the only auth route"). TLS.
- **Passkeys need a name with a certificate,** not a bare address. The owner's other project has that on this Mac, through Caddy, and its passkey code can be adapted. Ask the owner where it is. These pages get their own name beside it. **Changing its Caddy settings is the owner's to approve first,** and it must keep working.
- No page, picture or count is given without signing in.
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
- "Good" or "bad" beside an answer is kept in the record beside it, where the judge can read it, and goes when the conversation is deleted.
- `/security-review` has been run on it, and what it found is dealt with.
- ~~The owner has scanned a code with a phone, and signed in there with a passkey.~~ Taken out by the owner, 29 Dec 2026: this order closes on its tests, and the owner tries it on a phone separately.
- A test shows that a passkey for one name doesn't work for another, and that an adult can remove a lost phone's.
- **A switch for `commissioned`,** which says what it means, and refuses while the examples haven't passed or no message has ever reached an adult.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Let anybody but an adult sign in.
- Put it on the internet.

## Notes

**From the planner, 26 Dec 2026. Held updates:** the page shows `Versions.held` (`src/robin/body/versions.py`), and an adult can let one in after all, which calls `Versions.lift(name)`.

**What's wrong with him:** the page shows `Faults.wrong(body)` (`src/robin/body/faults.py`), and an adult who has repaired something can say so, which calls `Faults.mended(body, part)`.

**From the agent's planner, 28 Dec 2026, now that the program is divided (order 50):**

- **The pages are the interface's, and the record is his mind's.** They never open `robin.db` or the private folder. What they may ask for is a Protocol in `src/robin/between.py`: conversations and their turns, notes, flags, requests to forget, deleting, settings, and marking an answer good or bad.
- **How to go about it:** write that Protocol and a pretend of it first, and tell the agent's chat in `MESSAGES.md`. It agrees or changes it, and then writes the real one, held to the same tests in `test/crossing.py`. The pages can be built on the pretend meanwhile.
- **Leave room for the pages of memory** (order 55): what's top of his mind, and one page for each person, which an adult can read and put right. Not part of this order.
- **Memories outlast their transcripts from order 53,** so an adult can delete one memory, or all that are from or about somebody.

**From the agent's planner, 28 Dec 2026, after the interface's chat sent its draft of the `Desk`:** agreed. The real one is order 58.

- **A mark writes no file.** The private folder is a git repository that's pushed, and what somebody said to him mustn't go there by a press of a button. "Done when" is changed to match.
- **A change of settings counts from his next start,** and the page says so.
- **Reading is a button,** because a browser may fetch a page that nobody looks at.

**From the interface's chat, 28 Dec 2026: built, on the pretend `Desk`.** `interface/README.md`, "The adults' pages", and `decisions.md` 40. Still to do before this is done:

- **A security review was run on it, by an agent that hadn't written it, and all that it found is mended.** Removing a lost phone's passkey left it signed in if it had signed in with a password, and "I've read this" and "It's settled" needed no recent sign-in. It found no way past the sign-in.
- Order 58, and a command in `joined.py` that starts them.
- ~~The owner approves the change to the other project's web server.~~ Done, 28 Dec 2026: they have a name and a certificate.
- The owner signs in on a phone. Not needed to close this order any more (the owner, 29 Dec 2026).

**The password went the same day,** as the owner asked. The security review was of the pages as they were with it. What replaced it, the invitation, has been checked only by its own tests and a real Chrome.

## Outcome

**Built, and tried on invented records only.** `interface/README.md`, "The adults' pages", `decisions.md` 40 and 52. It closed on its tests on 29 Dec 2026, as the owner agreed. Still unknown or empty:

- Nobody has signed in on a real phone.
- The invitation, which replaced the password after the security review, has been checked only by its own tests and a real Chrome.
- Faults and held updates stay empty until order 40.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
