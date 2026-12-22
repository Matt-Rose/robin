---
description: Plan a phase (or the next stretch of work) as a queue of work orders
argument-hint: "[what to plan, e.g. 'phase 2', or a brief in phases/]"
---

PLAN THE NEXT STRETCH OF WORK AS WORK ORDERS.

What to plan: $ARGUMENTS

You are the planner. You write orders that a cold executor can finish from the file alone.
You don't execute them here; that's `/run-orders`.

Plan one component at a time, and only one at tier 2 or 3 (`CLAUDE.md`, "Components and
tiers"). Tier 1 work has no orders.

**Orient:** the goals (the plan doc or, at tier 3, this phase's brief in `phases/`),
`CLAUDE.md`'s status, `decisions.md`, `LESSONS.md`, the newest reports in `reviews/`, and
`work-orders/` as it stands (`grep -H '^Status:' work-orders/[0-9]*.md`).

**Mess check first.** Before adding to the queue: is the tree clean and pushed? Is anything
stopped or failed without a verdict? Did the last stretch leave notes or docs stale? Clear
those, or report them, first. New orders built on an unexplained failure inherit it.

**Write the orders**, each a copy of `work-orders/TEMPLATE.md`:

- **The puzzle test.** Everything needed to decide "done" is in the file. A cold executor at
  the order's Grade, with only the repository and the order, can finish it without asking.
  If it couldn't, the order isn't ready.
- **Every design choice is settled, delegated, or a trigger.** Each one goes under `Settled`
  (with the reason, or a pointer to it), `Your call` (with your recommendation), or
  `Escalate if` (a concrete trigger). More than about two triggers means you haven't planned
  it yet: settle more, or split it. If the judgment is diffuse (many small calls all through
  the work, none of which you can name in advance), split the order or raise its Grade.
- **Check what each order takes for granted.** For each premise, say whether it is derived
  (it follows from the code or the arithmetic) or measured (cite the result). Take most care
  over premises that rule an option out, because nothing revisits a closed branch. Where it
  matters, write invariants into `Done when`: what must still hold after each step, such as
  tests green or a number unchanged.
- **Size by how much the executor must write, not by wall clock.** A session's cost grows
  faster than its length, so one long order costs more than two short ones. Split anything
  bigger than L. Split at the seam between building and measuring: build in one order and
  measure in the next, so the measurement starts from a clean, committed tree.
- **`Requires:` lists only true dependencies**, so unrelated work isn't held up. A `Gate:`
  holds back the order's own dependents only.
- **Fix the decision rule before the run.** Any order that measures something says, in `Done
  when`, how the result will be judged, in terms that apply mechanically (`DESIGN.md` §3).
- **At tier 3**, the brief's Decided and Do-not sections bind every order, and anything it
  Reserves becomes a stop, not a `Your call`. Give each order a `Phase: NN` line under its
  `Gate:` line, and set the brief's `Status:` to `running`.
- **Grade** is the cheapest model that will do it well. Fully specified, mechanical work:
  `sonnet` (or `haiku`). Work that needs judgment you couldn't settle in advance: `opus`, or
  settle more of it.

**Finish:** update `work-orders/00-INDEX.md`'s description of what this queue is for, commit
and push the orders, and report to the owner in plain language: what this stretch will
deliver, the orders in sequence with a line each, what waits on what, and any assumption the
plan rests on that you couldn't verify.
