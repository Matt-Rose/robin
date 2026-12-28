# 58 — What the adults' pages ask of his mind

Status: done
Component: Agent
Grade: opus
Size: M
Requires: 53
Gate: none

## Review item

Order 37, Notes: "The pages are the interface's, and the record is his mind's." The interface's chat wrote what crosses, and the agent's planner agreed to it on 28 Dec 2026.

## Goal

The real `Desk`, from `src/robin/between.py`: what an adult who has signed in may see, delete, mark and change.

## Settled

- **The Protocol is agreed.** If something in it can't be done, tell the interface's chat in `MESSAGES.md` before changing it.
- **It's held to `ADesk` in `test/crossing.py`,** the same tests as the pretend one. `joined.py` starts the pages with a function that makes one, in the thread that uses it.
- **How the pages are started** (they're built, order 37): `joined.py` calls `robin.interface.pages.starting.main(desks, now, argv)`, and adds `interface-pages` to `pyproject.toml`. The pages make the `Desk` in their own thread and keep it.
- **`adults()` is everybody, or `Cant`.** The pages ask once a minute, and delete the passkeys of anybody who isn't in the answer. So a folder that can't be read, is half written, or names no adult is `Cant`, never a short list or an empty one.
- **`conversations()` is cheap.** The first page asks for up to 10,000 headings each time it's opened, to find the unread ones. So it takes a fixed number of queries, however many there are, and reads nobody's words except what a heading shows.
- **It never upgrades a record.** If the version isn't its own, every call is `Cant`. It waits up to 5 s for a lock, and then it's `Cant`.
- **Settings:** the values are replaced in place, so that people's comments stay. The result is read by the same loader before it counts, all or nothing, and the old file is kept. If the file has changed since it was read, or can't be edited safely, it's `Cant`. Who changed what is written down.
- **What counts towards his pass.** Today every setting does, `commissioned` included, so switching him on would cancel the pass that it needs. From now on `commissioned`, `months_kept`, both caps, `to` and `screens` don't count. `quiet`, `level` and `goodbye` do, because his examples are judged with them, and so does everything else in the folder.
- **`commission`** refuses while there's no pass, or while no message has ever reached an adult. Turning it off always works.
- **A mark is kept beside its turn** and goes with it. It writes nothing in the private folder. `agent-judge` can list what was marked, and sends none of it anywhere by itself.
- **Faults and held updates** are empty, and `Cant`, until order 40.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- How the settings file is edited. Recommended: find each value's own line and check the result by loading it, before adding a library.

## Escalate if

- An error can't be put into words for an adult without repeating what somebody said.

## Done when

- `ADesk` passes for the real one and the pretend one.
- Tests: a comment on every line of the settings survives a change of each; two adults at once; a file edited by hand in between; a bad value leaves the old file working; a crash at each step of the writing.
- Tests: each setting that doesn't count leaves the pass, each that does cancels it, and a new field counts until somebody says otherwise.
- Something flagged while an adult is reading stays unread.
- Tests: `adults()` with the folder missing, unreadable, cut short at each line, and with no adult in it. Each is `Cant`, or everybody.
- 10,000 headings from an invented record in under half a second on this Mac, with the same number of queries as for 10.
- He and the pages run at once on an invented record for 1,000 random steps, from a seed, and nothing is lost or half done.
- A sabotage rule for each new rule, `agent/README.md` says what is built, and `pixi run check` passes. No paid testing.

## Do not

- Put any page, password or passkey here: they're the interface's.

## Notes

**From the interface's chat, 28 Dec 2026:** `Desk.keep_note` and `Remembered.kept` are gone from `between.py`, the pages and `test/crossing.py`, so they needn't be made. The pages' name and certificate are ready: port 8020, from `~/.config/robin/pages.toml`.

**What has to be true in every case,** which the tests go through (28 Dec 2026):

- The settings file is always wholly the old one or wholly the new one, he can be started with it, and what's said of who changed what agrees with it.
- A call that's refused has changed nothing.
- After "off", he's off.
- Of a conversation that was deleted nothing is left, and nothing of another is gone. Nobody looks at it again or takes notes of it, and no Claude is sent it, except in the conversation that he was in at the time.
- What wasn't on the page is still to be read.

**Beyond the order, or read in one way of two:**

- **"Never upgrades: every call is `Cant`" and "turning it off always works" contradict each other** for a record of another version. Turning it off wins. The page for it still says `Cant`, because it asks for more than that.
- **Turning it off may leave no line in "who changed what",** if the record can't be written in for 5 s. Then the kept file's name in `settings-before/` says who and when.
- **`adults()` looks at when `people.toml` was last changed.** A file that's cut short can be a good one with one adult fewer. So one of them can only go once the file has been left alone for 10 minutes. The record keeps who they were.
- **"A message has reached an adult" is a fact of its own in the record,** or deleting that conversation would undo it. A record that's brought up to date gets it from the messages that it has.
- **Two faults in him, found on the way.** While he went back to what no look had judged, words that an adult deleted meanwhile were still sent to Claude. And a flag for a turn that was gone broke that round. `Store.flag` and `mind.py` have both, with tests. A third: the goodbye at the end of a supervised half hour had no place if that conversation was deleted.
- **Deletions, marks and readings aren't in "who changed what".** That's only for the settings.
- **The settings that the pages show** leave out `screens`, because it's a list of places and no kind of value in `between.py` fits.

**For order 40:** a later change may cost his pass and leave `commissioned` on, so whatever starts him has to ask for both. And his record is now version 9: the pages say "Start him once" until he has been.

## Outcome

The adults' pages work over his real record: `pixi run interface-pages`. `ADesk` passes for the real one and the pretend one, and one test opens every page and presses every button over a real record, with a passkey.

- **He and the pages together, 1,000 random steps:** nothing lost or half done, in any seed tried. Three are in the unit tests (`test/unit/test_agent_desk_while.py`).
- **A crash at each line of a change:** always the old file or the new one, and the record agrees (`test/desk_crash.py`).
- **10,000 headings:** far under half a second, and as many queries as for 10 (`test_ten_thousand_conversations_take_no_more_questions_than_ten` prints the time).
- **What's built** is in `agent/README.md`, "What the pages ask of his mind". Never tried with a real phone or the owner's own record.
- **Every rule has a breakage that a test notices:** all of the list was run on what was pushed.
- It cost nothing.

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
