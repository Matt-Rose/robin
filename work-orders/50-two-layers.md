# 50 — The mind and the interface, as two layers

Status: done
Component: Agent
Grade: opus
Size: L
Requires: 36, 38, 39
Gate: none

## Review item

The owner, 27 Dec 2026: "I think we should split the Mac project into two clear layers: the interface to the robot and the mind. The interface layer handles audio transcription and synthesis, mapping, alerts, web page and so on. The mind layer handles the guardrail system prompts, the memory, and the Claude API calls." And: "All good to separate the layers in the codebase now. Ideally one Claude code can work on each in parallel, like the pi and pico layers."

## Goal

Two packages that never import each other, with one small file between them that says what crosses. After this, one chat can work on each without waiting for the other. **Nothing that he does changes.**

## Settled

- **The mind stays where it is,** in `src/robin/agent/` and `agent/`. Renaming it would touch every document for no gain. It has: his instructions, the private folder, Claude, the check, the second look, flags and their levels, the record, memory, the nightly job, the cap, the pass on record, and the judge of what he says.
- **The interface is new:** `src/robin/interface/` and `interface/`. It has: hearing, his voice and how a word is said, the fixed lines as sound, sending to the adults' phones, the terminal, fetching the models, and the trials of hearing and voices. The pages, who's speaking, sight and mapping will go there later.
- **What crosses is in one file,** `src/robin/between.py`: plain values and protocols, with no I/O and nothing imported from either side. `src/robin/body/wire.py` is the model for how it should read. Whoever changes it tells the other side first.
- **One program and one process, as now.** One joining module may import both, and nothing else may. A test reads the imports, as `test_agent_way_out.py` does.
- **The mind decides whether to alert somebody, and the interface sends it.** The flag and its message are still written in one step, before anything is sent (`decisions.md` 35).
- **Nothing is spoken or shown that the check hasn't signed,** and that's still asked at the last moment, in the interface, by something that the mind gives it. It mustn't become possible to say a sentence by going round it.
- **Who's speaking crosses as a label with how sure it is:** a name, "a child" or "a person" (the owner's words, `agent/memory-plan.md`). Today only the terminal gives one, from its switches. What the mind does with it doesn't change here.
- **The record belongs to the mind.** The interface gets what it needs of it through a protocol, never the file or a table.
- **His instructions, tools and models are the same to the letter.** So the fingerprint in `passes.py`, for the stand-in, is the same before and after.

## Your call

- What `say.py`, `log.py`, `config.py` and the names in `private.py` become. Recommended: `say.py` in the interface, the log and the keys in a small shared place, and the names as plain values that cross.
- Where the joining module is, and how the judge makes him without the interface. Recommended: `build()` stays in the mind and takes a mouth.
- The commands' names. Recommended: `interface-hear`, `interface-voices` and so on for what moves, and no old names kept.
- **How `agent-sabotage` can finish sooner.** All 700 rules took about 2 to 3 hours. Each layer gets its own list and only its own tests. Recommended too: run first the tests likeliest to notice. No rule may be dropped, and none tried on fewer tests than its own layer has.

## Escalate if

- Something can't be divided without changing what he does.

## Done when

- A test fails if either side imports the other, if `between.py` imports either, or if anything but the joining module imports both. Break each on purpose to see it.
- Each side's tests run without the other: the mind's with a pretend interface, and the interface's with a pretend mind. Both pretends are in `test/`, and a test holds each to the protocols in `between.py`.
- The same tests exist as before, and pass. Say how many there were and are. One that had to change is listed, with why.
- Every sabotage rule is still there, in one list or the other, and **all of both are run and noticed.**
- The stand-in's fingerprint is the same before and after.
- `agent-type --stand-in` holds a short conversation with the real Claude, in a home folder of its own, for a few cents at most.
- `interface/README.md` has what `agent/README.md` said about the parts that moved, moved and not copied. Each README says what crosses, or where to read it. `CLAUDE.md`'s commands are right. `pixi run check` passes, and still runs everything.

## Do not

- Change what he does, says, keeps or sends, or mend anything that you find on the way: report it.
- Change `src/robin/body/`, or anything of the controllers'.
- Build anything from `agent/memory-plan.md`.
- Set the tier of the new component, or change "Components and tiers" in `CLAUDE.md`. That's the owner's, and the planner's to write down.

## Notes

**From the executor, 28 Dec 2026, what I decided that the order didn't:**

- **A fourth label, "an adult".** The order has a name, "a child" and "a person". But `--adult` says that an adult is typing and not which one, and quiet hours go by it. So it crosses as that label, and only that one, given as certain, makes the mind take somebody for an adult. A name makes nobody one yet, as before.
- **Where things went.** `robin/shared/` has the log, the keys and two small helpers, and imports neither side. `robin/joined.py` starts `agent-type`, `interface-tell` and `interface-hear`, because each needs something of both. `build()` stays in the mind, in `whole.py`, which was `main.py`, and takes a mouth. The judge gives it one of its own, which refuses what isn't signed too.
- **The interface never sees the check.** It's given something that knows a signature, and asks it when the sentence would be said.
- **`agent-type` keeps its name,** because it starts the whole of him. The others that moved are `interface-…`, and the old names are gone.
- **`joined.py`'s own rules are in the mind's sabotage list.** They're tried on `test_joined.py` first, then on the mind's tests.
- **Sabotage finishes sooner in two ways.** Each rule is tried in a copy where the other side isn't there, on that side's tests. And the test that noticed it last time runs first, from `noticed.json`, which each run writes. If that test doesn't notice, all of that side's tests run, as before. So no rule is tried on fewer. The first full run of the mind's list, with nothing to go by, took 55 minutes, and the next one 6. The interface's took 50 seconds, and then 15.
- **One rule was missed in that first run,** because its test had gone to `test_joined.py`: a record that can't be read at all. The mind has a test of its own for it now.
- **Both pretends are held to the real thing by the same tests,** `test/crossing.py`: whatever the interface counts on from the record is asked of the real record and of the pretend one, and the same for his mouth.
- **The fixed lines would be made again, once,** because a line's file is named after the programs that made it and their imports have changed. Nothing uses them until order 40.

## Outcome

**His mind and the interface are two packages that never import each other.** `src/robin/between.py` says all that crosses, `src/robin/joined.py` is the only file that puts them together, and `test/unit/test_layers.py` fails if anything else does. That was broken in eleven ways, and it noticed each.

**Nothing that he does has changed.** The stand-in's fingerprint is the same. A short conversation with the real Claude, as the stand-in and in a home folder of its own, cost 1.1 cents and went as it should. Each side's tests pass in a copy where the other side isn't there. Every rule of both sabotage lists was broken and noticed.

`agent/README.md` and `interface/README.md` each say what's on their side and what crosses. The new component has no tier yet: that's the owner's.

## Verdict

**Accepted, 28 Dec 2026.** The planner read the diff of everything that decides, checks, records, speaks and sends: apart from who hands what to whom, only names and places changed. Checked at `2c753e0`:

- `pixi run check`: PASS, 4,076 passed, 1 skipped. Before order 50 it was 3,885.
- Both sabotage lists in full: 577 of 577 in 6 min 27 s, and 149 of 149 in 19 s. Three of those break nothing, on purpose, so that's all 723 rules.
- The two lists beside the old one, by program: none of the 718 is lost, 5 are new, none is in both, and the 11 that were reworded only follow a changed name.
- His public instructions and the stand-in are untouched, and so is the owner's record.

A code review found one fault, and the planner reproduced and mended it: a worktree under `.claude/worktrees` made `test_layers.py` fail, and so blocked every commit.

**Left for order 53:** the record says once for a whole conversation whether an adult began it. That's right while only the switches tell. Once each line has its own label, that and the notes must go by the line.
