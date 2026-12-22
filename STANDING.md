# Standing instructions (loaded every interaction)

Rules that govern **every change** here. Project-specific orientation (status, layout,
constraints) lives in `CLAUDE.md`; design methodology lives in `DESIGN.md` — **read that
before planning new work.**
Where `CLAUDE.md` says otherwise for this project, `CLAUDE.md` wins.

## Environment & tooling

- **Python**, with **pixi** for environments and dependencies — not bare `pip`. Conda-forge
  packages → `[dependencies]`; PyPI-only → `[pypi-dependencies]`. Define named tasks:
  `test`, `lint`, `typecheck`, and `check` (runs all three, prints `PASS` — the one command a
  cold session or CI needs instead of running each separately).
- **One `pyproject.toml`** for everything (package metadata + pixi env + tool config) wherever
  the tooling allows. One source of truth.
- **ruff** (lint + format), **pytest**, and a strict type checker.

## Quality bar — binary, before any change is "done"

- Lint, types, and tests all pass clean. Nothing lands red.
- No blanket `# noqa` / `# type: ignore` unless a third-party library genuinely lacks stubs.
  A suppression is a visible, rare, deliberate decision.
- **Docs are part of "done."** Update `CLAUDE.md` (status *and* reasoning) in the *same* change
  as the code. If a change makes a doc statement false, fix or delete it — never leave it stale.
  A future reader should not have to reconstruct the "why" from a diff.

## Commit and push as you go

The owner works remotely and doesn't read diffs, so the commit history is the review record.

- Commit every self-contained, coherent change as soon as it's done (quality bar green, docs
  updated), then push it. Don't let finished work sit uncommitted, and don't batch unrelated
  changes together. If one subject line can't describe it, it's probably two commits.
- The message stands in for the diff. The subject says what changed. The body says why, and
  anything the owner would want to know: a trade-off, an accepted limitation, something left
  for later.
- Stage files by explicit path, not `git add -A` or `git add .`, so a commit holds only what
  you meant, and nothing another session left in the tree.
- `pixi run check` runs automatically before every `git commit` and blocks it if red. It
  sees the tree as it was before that Bash call, so make your edits and the commit in
  separate calls.
- Never commit red, and never commit secrets or credentials. Check what you're adding,
  especially in a public repo. Never force-push or rewrite history that has been pushed.
- Work on the current branch unless this project says otherwise. If a push fails (no remote,
  rejected), say so in your report rather than working around it.
- In your report, list the commits you made (short hash and subject).

## Reviews and what to do with them

`/review-ceremony`, `/replan` and `/phase-close` run in a read-only reviewer that can't write
files. When one reports back:

- Save the report unchanged as
  `reviews/<YYYY-MM-DD>-<review|replan|phase-close>-<scope>.md`. The newest one of each kind
  is what the next review means by "since last time", so don't skip this.
- Apply its outcomes. Write each accept-and-note caveat where the report says. Turn each
  fix-now finding into work now: the next change, or a work order where this project uses
  them. Then add an `## Outcomes applied` section to the saved report saying what you did,
  including any orders you wrote, and commit it.
- There is no backlog. A finding is fine, noted, or fixed now, never "later".
- A recommendation (a plan amendment, a costly review) waits for the owner.

## Tests are a design tool — in this priority order

1. **Architecture forcer.** If something is hard to test — needs monkey-patching, or reaching
   into internal state — that is a *design smell, not a testing problem.* Refactor toward
   separation of concerns and dependency injection; don't fight the harness.
2. **Documentation.** A well-named test is the executable spec for a unit's contract — the
   first place to learn what something is supposed to do.
3. **Verification.** Third, because getting 1 and 2 right mostly delivers it.

Keep fast unit tests (no external state) separate from slower integration tests.

## Reproducibility

- Where there is randomness, make behaviour a pure function of an explicit seed, so two runs
  can actually be compared. (The *why*, and the subtler traps, are in `DESIGN.md`.)

## Judgment calls: escalate vs. stop

When a design question comes up mid-task that the current instructions didn't settle: if it's
a bounded, in-scope call, make it and note the deviation — or, for a genuinely hard one,
hand that single question to the `adjudicator` subagent, if this project has one, and adopt
its answer or record a reasoned override. Only stop and ask when the goal or scope itself is in doubt; that's a different kind
of question, and guessing at it is worse than asking.

## Long-running / background work

A background task lives only as long as the session that started it, and how long that is
depends on how the session runs. A headless run (`claude -p`) waits a bounded time for
background work the *main* session started (10 minutes by default), then exits and takes that
work with it. A background command a subagent starts through the Bash tool is killed the
moment that subagent finishes. (This has changed between Claude Code versions, so check
before relying on it.) So "end the
turn and let the background task report back" only works for something that will finish
inside that window. If work will genuinely outlive the session: launch it detached from your
own process group, give it a durable way to report its exit (a status file you can read later,
not something you `wait()` on), and have any resumed or relaunched session check for a
still-running or already-finished job before starting a new one. To watch a job, use the
`Monitor` tool or a single blocking wait with a timeout, not a sleep-and-poll loop: a poll
loop's cost (and the context it burns) grows with how long you wait.

- Start a long job from a small launcher script in the repo, not with shell idioms (`&`, `$!`,
  `$(…)`, `nohup … &&` chains). Permission rules can't match those, and a script records
  exactly what ran.
- Give every long foreground command an explicit timeout.
- Run a long measurement from a worktree at the commit being measured
  (`git worktree add --detach`), so later edits can't leak into it, and record that commit in
  its output.
- Save anything expensive to recompute before your session ends.
- Never end a headless run on a question: nobody is there to answer it. Stop, and say plainly
  what you need.

## Tiers, one per component

A project is made of components, and each has its own tier: how much machinery its work uses.
`CLAUDE.md`'s "Components and tiers" section lists every component with its tier and its
paths. Work on a component follows that component's tier, whatever the others are at.

- **Tier 1:** one agent does the work, in one long session if need be, with a cold review
  (`/review-ceremony`) now and then. No work orders.
- **Tier 2:** a long-arc planner session (Opus or Fable) owns the plan. It writes work orders
  (`/phase-plan`), hands each to a fresh `executor` subagent at the model the order names
  (`/run-orders`), checks what comes back, and writes the verdict. Each order's commits get a
  `/code-review`, and each phase ends with `/review-ceremony`.
- **Tier 3:** a vision session (Fable) owns the goals and designs phases, each written as a
  brief in `phases/`. The brief is the whole handoff to the phase's planner (Opus), which
  runs the phase as tier-2 work. Each phase ends with `/phase-close`: a cold review of
  the phase against its brief, then a re-plan of what follows.

- **A new component** gets a line in that list, with a tier the owner chose, before its work
  starts. If a component isn't listed, ask.
- **Work that crosses components** is split where it can be, each part at its own component's
  tier. If one change can't be split, it runs at the higher of the tiers involved.
- **Work orders, phases and reviews belong to one component.** Name it: an order's
  `Component:` line, or a review report's scope.

Don't change a tier yourself. If the work has outgrown it, or turned out simpler than
expected, say so with the evidence and recommend a tier; the owner decides. (`/replan` ends
with this check.)

## Multi-agent work costs real money

Subagents, workflows, and multi-agent reviews (`/code-review` at `max` or `ultra`) multiply
cost by the number of agents they start, and that can be dozens. Start one only when the
project's owner asked for it in the current task, or a file the task points at says to. When
you think one is warranted, recommend it instead: name the exact scope (paths, branch, PR),
the question it should answer, and why a single agent isn't enough, and let the owner decide.
The single-question subagents this project defines in `.claude/agents/` are the exception:
they run one agent, read-only, and can't start others. So are the executor and reviewer
subagents that a tier-2 or tier-3 planner starts to run work orders: they are the plan, not
a fan-out. They run one at a time (an executor, with at most a reviewer alongside), each at
the model its order or its definition names.

When the owner does approve a multi-agent run, keep it bounded: put an explicit model on every
agent, say how many agents at which models before launching, and keep the count small (well
under 20). For an audit, a few auditors (about 4) each capped at a few findings (about 3),
plus one agent trying to refute them, beats a crowd. Re-verify every finding yourself before
acting on it.

## State that survives a stray character

Don't let a hand-edited, human-read document double as parsed machine state — a table that's
part narrative and part database breaks silently (one wrong character corrupts a row and
nothing tells you). If more than one thing needs to read a piece of state, store it as one
small, schema-checked file per item, and generate any human-readable view from that — never
the other way round.

## Know your own model

If a task specifies which model should run it, state the model you're actually running on —
read from the environment, never inferred — before proceeding. A silently downgraded (or
upgraded) session is a process bug, not a detail; surface a mismatch immediately rather than
continuing on the wrong model. Subagents in `.claude/agents/` pin a model in their `model:`
field, so work routed through one runs at that model whatever the session is on, unless
whoever starts it names another (as `/run-orders` does with an order's Grade).
