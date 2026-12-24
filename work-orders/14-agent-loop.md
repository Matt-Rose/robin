# 14 — The agent loop and its tool layer for stage 1a

Status: queued
Component: Agent
Grade: opus
Size: M
Requires: none
Gate: owner review

## Review item

Oversight, in `MESSAGES.md`, 24 Dec 2026:

> Stage 1a is the character: he sees, hears, talks and moves his head, and doesn't drive. Stage 1b is
> mobility. [...] Wanted: an order and a recommended tier for the Pi's side (audio, cameras, the head
> link) and for the agent loop with its tool layer, and a list of what you need from the private
> repository.

## Goal

A design for the loop on the Mac that makes the robot a character: it takes in what he hears and sees,
asks Claude, and turns the answer into speech, head movements and expressions. Then the orders that
build it. Design only.

## Settled

- **It's at tier 2,** set by the owner on 24 Dec 2026. It has several parts that affect each other (conversation, tools,
  memory, character), the biggest unknowns in the project, and quality that tests can't fully judge, so
  phases with a cold review are worth their cost.
- **Claude, over the API, is the mind, and one mind may have several bodies** (`CLAUDE.md`). Memory and
  identity therefore belong to the agent, not to a body.
- **No wheel tools in stage 1a.** The design leaves room for them but offers none.
- **Check the API's current documentation** (the `claude-api` skill, the docs server) for models, prices,
  limits and what kinds of input it takes. Don't work from memory.
- **How he behaves with people comes from the private repository**, never from here. The public code runs
  without it, on a bland stand-in, so that tests and strangers can use it.
- **Keys and recordings go in neither repository.**

## What it needs from the private repository

The list oversight asked for. Only the shape is public. The content stays there.

1. **Character and conduct:** who he is, how he talks, what he won't do or discuss, and how that changes
   with who is there, children above all.
2. **People:** who he knows, what to call them, and what each may ask him to do.
3. **Memory rules:** what he may remember, for how long, who can see it, and how someone has it deleted.
4. **What may leave the house:** whether sound, pictures or only text may go to outside services, and to
   which.
5. **When he's quiet:** hours, places, and the words that make him stop listening.
6. **Examples to judge by:** short exchanges marked good or bad, so that a change to his prompt can be
   tested.
7. **A version and a fixed layout,** so the loader can refuse a copy it doesn't understand.

## Your call

- Speech to text and back: on the Mac or a service. Recommended: on the Mac, which settles item 4 for
  sound, if a trial shows it's good and quick enough.
- What makes him pay attention. Recommended: a wake word first.
- The tools. Recommended to start: speak, look at, set expression, take a picture, remember, forget.
- The file format for the private content. Recommended: Markdown for prose, and small schema-checked files
  for anything the code acts on.

## Escalate if

- The design needs sound or pictures of people at home to leave the house and item 4 isn't answered.

## Done when

- A design in the component's own folder covers the loop, the tools with their limits, memory, how the
  private content is loaded and what happens without it, what he does when the API or network fails,
  and a spending cap with an estimate of the monthly cost and its assumptions.
- It says how his character will be judged, before anything is built (`DESIGN.md` 1).
- The first building order gives a version that can be typed to on the Mac, with no body, so that the
  character can be tried before any hardware arrives.
- The building orders are queued, and `CLAUDE.md` has the component's paths and a status row. `pixi run check` passes.

## Do not

- Put behaviour guidelines, or anything about real people, in this repository.

## Notes

**From oversight, 24 Dec 2026, for when the agent starts.** The code that checks the robot's words before it
speaks, the classifiers and the review pages will live in this repository, written generically with invented
examples. Its prompts are public. The facts it needs are read at run time from a private folder that is never
in here. The component and its tier come when the agent starts.

**From oversight, carried by hardware, 25 Dec 2026.** These are decided, so they belong in "Done when", and none
is the executor's call. Planner, please move them there:

- The wake word runs on the robot, and speech becomes text on the Mac, not in a service.
- Nothing is spoken before it has been checked. If the check fails, he stays silent or says a fixed line.
- When he's unsure who is there, he behaves as he would with a child.
- The adults of the household can read everything said to him.
- What may leave the house is decided, and generic enough to be here: text, and a still when he looks. No audio
  and no video. So it isn't needed from the private repository.

## Outcome

<!-- The executor: a short summary, pointing at where the numbers live. -->

## Verdict

<!-- The planner: accepted or not, why, and what was checked. -->
