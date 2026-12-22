---
description: Execute a numbered work order from work-orders/ (a self-contained task queue)
argument-hint: "<n>, e.g. 3"
---

Execute work order $ARGUMENTS from the `work-orders/` directory.

## The work-order contract

A work order is a **puzzle**: everything needed to decide "done" is in the file. Read
`work-orders/00-INDEX.md` for what the queue is for, then the numbered file itself
(`work-orders/NN-slug.md`). Its header lines (`Status`, `Grade`, `Size`, `Requires`, `Gate`)
are explained in `work-orders/TEMPLATE.md`. Its `Done when` section is the definition of done,
its `Do not` section is binding, and its scope is not yours to expand.

Every open design question in the file must resolve to exactly one of:

- **Execute** — settled in `Settled`, or left to you in `Your call` with a recommendation. Do
  it; note any deviation in your report.
- **Escalate** — an `Escalate if` trigger fires, or a bounded, in-scope judgment call surfaces
  that the order should have named. If you can start subagents, hand that single question to
  the `adjudicator` (never the whole order): give it the question, the options you see, and
  pointers to the relevant files, since it starts fresh. Adopt its answer or record a reasoned
  deviation, and continue. If you can't (you're running as the `executor` subagent), stop
  instead: put the question, the options and your recommendation in your report and finish
  `STOPPED`; the planner answers. Either way, more than two unplanned escalations means the
  order itself was under-planned. Stop and say so rather than consulting your way through.
- **Stop** — the question is about goals or scope, not execution: the frame itself is in doubt.
  Stop and report; do not guess, and do not escalate a scope question to a subagent (that's a
  re-plan, not a judgment call — see `/replan`).

Check every order named in `Requires:` is done (its `Status:` line, and `git log`) before
starting. If not, stop and say so rather than working around it.

If an order is blocked pending review, that block applies to its own dependents only — not to
unrelated queued work — unless the order explicitly says the gate is queue-wide (rare: shared
machinery, not just a shared queue).

State the model you're actually running on (read from the environment, never inferred) before
proceeding, and compare it with the order's `Grade:`. A silent mismatch is a process bug —
surface it immediately rather than continuing on the wrong model.

## Long-running work

If the order's work might outlive the session that runs it, read `STANDING.md`'s
"Long-running / background work" section before launching anything. A background task dies
with the session that started it (or with the subagent that started it), and a headless run
waits for it only so long.

## Finishing

Done means: every `Done when` criterion met; the project's aggregate check green
(`pixi run check`, if this project uses pixi — see `STANDING.md`); docs updated in the same
change (per `STANDING.md`'s quality bar); and the order's `Status:` line changed from
`queued` to `done`, `stopped` or `failed`, with its `## Outcome` section filled in. Keep the
outcome a short qualitative summary that points at where the numbers live rather than
copying them (see `DESIGN.md`'s "capture knowledge as you go").

Then run `/code-review` over your commits at its default level (never `max`/`ultra` unless
the order says so), and fix each verified finding or record it as accepted. If you're
running as the `executor` subagent, skip this and say so: the planner runs it.

Your report, which is your final message:

1. **What changed:** your commits (short hash and subject).
2. **Claims:** which standing claims (in `CLAUDE.md`, `decisions.md`, results docs) this
   strengthens, weakens or contradicts, and how. "None" is a fine answer.
3. **Numbers:** anything the order asked you to measure, and where it's recorded.
4. **Deviations and escalations:** each call you made that the order didn't settle, and each
   escalation (the question, the answer, whether you followed it).
5. **Review:** the `/code-review` findings and what you did about each, or that you left it
   to the planner.
6. **Safe to re-run from cold?** Whether a fresh session could run this order again from the
   file and get the same result, and if not, why not.
7. Last line, exactly one of:
   - `OUTCOME: DONE — <one line>`
   - `OUTCOME: STOPPED — <what you need, or why you stopped>`
   - `OUTCOME: FAILED — <what went wrong>`

Do not start the next order.
