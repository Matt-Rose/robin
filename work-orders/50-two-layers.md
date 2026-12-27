# 50 — The mind and the interface, as two layers

Status: queued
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

<!-- The executor records amendments here, and anything a later reader needs. -->

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
