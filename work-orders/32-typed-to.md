# 32 — Somebody to type to

Status: queued
Component: Agent
Grade: opus
Size: L
Requires: 14
Gate: none

## Review item

Order 14, "Done when": "The first building order gives a version that can be typed to on the Mac, with no body, so that the character can be
tried before any hardware arrives."

## Goal

`pixi run agent-type`: type to him in a terminal, and read what he'd say and the looks he'd give. Everything he says has passed the check, everything
is written down, and the spending cap holds. It runs on the private folder, or on the stand-in with `--stand-in`.

## Settled

- `agent/README.md`: "One turn", "The check before he speaks", "The private folder", "What it costs" and "When something goes wrong". Leave out sound, sight, flags and notes.
- **`say()` is the only way out,** in this version too, where it prints. It takes only what the check has signed.
- **The conversation is only ever added to.** What was heard goes to Claude as JSON made by the program.
- **Start with Sonnet 5.6 at low effort, and Haiku 5.5 with thinking off for the check.** Order 34 chooses for good.
- **The program and the check get their time, their Claude and their folder handed to them,** so the tests need no network, no key and no waiting.
- **The owner's other project may be read for ideas** (ask the owner where it is), and its code adapted, once the guard has passed it. Its name never comes in here.
- **`--supervised`** starts him for an experiment with a child, and stops him after 30 minutes: `agent/README.md`, "How we'll know it's good".
- The API key is in a file outside both repositories that only its owner can read. `~/.config/robin/agent.toml` says where.
- **Read the API's current documentation first** (the `claude-api` skill). Models, prices and limits in the design are from 25 Dec 2026.
- **Nothing from the private folder comes into this repository,** in code, tests, output that's committed, or a commit message. Tests use the stand-in.

## Your call

- The terminal's look. Recommended: his words, with looks in brackets and the time to the first sentence at the end.
- The stand-in's household and character. Recommended: two adults and a child with plainly invented names, and a polite, dull robot.
- The wording of the public half of his instructions, within the design's fixed rules.

## Escalate if

- Current models can't give a first sentence without a tool or a long think first, so that the design's marks don't work.
- Anything needs more than $2 of API use.

## Done when

- `pixi run agent-type --stand-in` holds a conversation of 10 turns with the real API, and `pixi run agent-read` prints it back, sentences that were stopped included.
- `pixi run agent-folder PATH` says whether a folder can be used, and if not, which file and field is wrong. A test for each refusal in the design.
- Tests show each of these ending in silence or a fixed line, with nothing unsigned printed: the check says no, says nothing in time, answers in the wrong shape, or can't be reached; Claude declines, stops half way through a sentence, or can't be reached.
- A test reads the imports, and fails if anything but `say.py` can send his words out.
- With a cap of a few cents, he stops at it, and a new turn doesn't start without room for its worst case.
- Typed words that pretend to be a note from the program, or a change of settings, reach Claude only as words that were heard.
- The log of a whole conversation holds no word of it. A test checks.
- `pixi run agent-sabotage` breaks each of those rules, and a unit test notices every one.
- `agent/README.md` says what is built and what isn't, `CLAUDE.md`'s status row is right, and `pixi run check` passes.

## Do not

- Build the judge, flags, memory between conversations, or anything with sound.
- Fall back to the stand-in when the private folder won't load.

## Notes

**Before it starts, the owner** makes two workspaces at Anthropic, one for him ($50 a month) and one for testing ($50), in the organisation that gets the
monthly credit from their Claude plan, with automatic top-up off, and puts each key in a file. The executor tells them how, if it isn't done.

**From the planner, 26 Dec 2026. The owner has given the go-ahead, and the keys may come later.**

- **The keys will be in `~/.config/robin/agent.key` and `~/.config/robin/testing.key`,** each holding one key and nothing else, readable only by their owner. `agent.toml`, beside them, gives their
  paths. The program refuses a key file that others can read, and never prints a key.
- **Every live run in this order uses the testing key,** and its $2 counts them all together.
- **Build and test everything else first.** If `testing.key` isn't there by then, commit and push what's done, leave the status as `queued`, and stop, saying which "Done when" lines still need a live run.
- **The private folder isn't in the new layout yet,** so `agent-folder` should refuse it today. That's right: say what it reported, without quoting the folder. The live run is on the stand-in.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
